"""Agent role catalog contract — TASK-0198 (SPEC-0033, DESIGN-0033).

Roles are executable configuration: a broken frontmatter, a write tool in a
read-only role, or a role file silently ignored by git would only surface at
delegation time. These checks pin the catalog.
"""

from __future__ import annotations

import re
import subprocess
from functools import cache
from pathlib import Path

import yaml

import tests._secret_scan as _secret_scan
from tests._paths import ROOT as _ROOT

_AGENTS = _ROOT / ".qwen" / "agents"

_READ_ONLY_ROLES = {
    "planner",
    "aspect-reviewer",
    "cybersecurity-engineer",
    "doc-researcher",
}
_WRITE_ROLES = {
    "backend-developer",
    "frontend-developer",
    "database-architect",
    "qa-engineer",
    "documenter",
}
# TASK-0221: writes exist, but only inside the harness it drives — never the
# product. The block is machine-read by _write_scope() below.
_SCOPED_ROLES = {"race-hunter"}
_READ_TOOLS = {
    "read_file",
    "grep_search",
    "glob",
    "list_directory",
    "web_fetch",
    "todo_write",
}
# lsp stays privileged on purpose (TASK-0205 D3): it can start a language
# server process, so the conservative side of the allowlist is the safe one.
_PRIVILEGED_TOOLS = {"edit", "write_file", "run_shell_command", "lsp"}
_FORBIDDEN_TOOLS = {"agent", "send_message", "cron_create", "cron_list", "cron_delete"}
_ALLOWED_TOOLS = _READ_TOOLS | _PRIVILEGED_TOOLS
_ALLOWED_FIELDS = {"name", "description", "approvalMode", "tools"}
_WRITE_APPROVAL_MODES = {None, "default", "auto-edit"}
_COMMON_CONTRACT_FIELDS = ("scope", "files", "commands", "evidence", "risks", "open_questions")
_CONTRACT_HEADER = "## Контракт выхода"
_ROLE_CONTRACT_FIELDS = {
    "planner": ("current_state", "plan", "decisions", "ac_test_matrix"),
    "backend-developer": ("tests", "ac_mapping", "observability"),
    "frontend-developer": ("a11y", "responsive", "tests", "ac_mapping", "observability"),
    "database-architect": ("schema", "migration", "rollback", "integrity", "performance"),
    "qa-engineer": ("coverage_matrix", "tests_added", "gaps", "flake_risks"),
    "cybersecurity-engineer": (
        "threats",
        "findings",
        "owasp_cwe",
        "exploit_path",
        "remediation",
        "residual_risk",
    ),
    "doc-researcher": (
        "sources",
        "verified_facts",
        "snippet",
        "conflicts",
        "confidence",
        "uncertainty",
    ),
    "documenter": (
        "what_changed",
        "docs_touched",
        "code_refs_verified",
        "stale_found",
        "status_updates",
    ),
    "race-hunter": ("hypotheses", "scenarios", "verdicts", "promotion"),
}


def _contract_block(body: str) -> str:
    start = body.find(_CONTRACT_HEADER)
    if start == -1:
        return ""
    rest = body[start + len(_CONTRACT_HEADER) :]
    end = rest.find("\n## ")
    return rest[:end] if end != -1 else rest


@cache
def _split(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path.name}: missing frontmatter"
    parts = text.split("---", 2)
    assert len(parts) == 3, f"{path.name}: unterminated frontmatter"
    _, raw, body = parts
    data = yaml.safe_load(raw)
    assert isinstance(data, dict), f"{path.name}: frontmatter is not a mapping"
    return data, body


def _roles() -> dict[str, Path]:
    names = _READ_ONLY_ROLES | _WRITE_ROLES | _SCOPED_ROLES
    return {name: _AGENTS / f"{name}.md" for name in names}


def test_all_ten_roles_exist() -> None:
    missing = [path.name for path in _roles().values() if not path.is_file()]
    assert not missing, f"missing role files: {missing}"


def test_frontmatter_contract() -> None:
    problems: list[str] = []
    for name, path in _roles().items():
        if not path.is_file():
            problems.append(f"{name}: file missing")
            continue
        data, _ = _split(path)
        unknown_fields = set(data) - _ALLOWED_FIELDS
        if unknown_fields:
            problems.append(f"{name}: unknown frontmatter fields {sorted(unknown_fields)}")
        if data.get("name") != name:
            problems.append(f"{name}: name={data.get('name')!r} != file name")
        description = data.get("description")
        if not isinstance(description, str):
            problems.append(f"{name}: description must be a string")
        elif len(description.strip()) < 40:
            problems.append(f"{name}: description too short ({len(description)})")
        tools = data.get("tools")
        if not isinstance(tools, list) or not tools:
            problems.append(f"{name}: tools must be a non-empty list")
        elif not all(isinstance(tool, str) for tool in tools):
            problems.append(f"{name}: every tool must be a string")
        else:
            unknown = set(tools) - _ALLOWED_TOOLS
            forbidden = set(tools) & _FORBIDDEN_TOOLS
            pascal = {tool for tool in tools if tool[:1].isupper()}
            if unknown:
                problems.append(f"{name}: unknown tools {sorted(unknown)}")
            if forbidden:
                problems.append(f"{name}: orchestration tools {sorted(forbidden)}")
            if pascal:
                problems.append(f"{name}: PascalCase tools {sorted(pascal)}")
        if "model" in data:
            problems.append(f"{name}: model must stay unset (inherit, D1)")
    assert not problems, problems


def test_fetching_roles_cannot_write() -> None:
    """Untrusted web content must never share a role with privileged tools."""
    for name, path in _roles().items():
        if not path.is_file():
            continue
        data, _ = _split(path)
        tools = set(data.get("tools", []))
        if "web_fetch" in tools:
            assert not tools & _PRIVILEGED_TOOLS, (
                f"{name}: web_fetch combined with {sorted(tools & _PRIVILEGED_TOOLS)}"
            )


def test_model_intent_and_skills_are_present() -> None:
    for name, path in _roles().items():
        if not path.is_file():
            continue
        _, body = _split(path)
        assert "Model intent:" in body, f"{name}: missing Model intent (R1)"
        assert "Знание:" in body, f"{name}: missing skills pointer (R2)"


def test_role_contract_tables_cover_every_role() -> None:
    expected = (_READ_ONLY_ROLES | _WRITE_ROLES | _SCOPED_ROLES) - {"aspect-reviewer"}
    assert set(_ROLE_CONTRACT_FIELDS) == expected


def _git(*args: str, input: str | None = None) -> subprocess.CompletedProcess[str]:
    """Every git call carries safe.directory: the CI container UID differs."""
    return subprocess.run(
        ["git", "-c", "safe.directory=*", *args],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
        input=input,
    )


def _git_check_ignore(relative: str) -> int:
    return _git("check-ignore", "-q", relative).returncode


def _check_ignore_many(paths: list[str]) -> set[str]:
    """One `git check-ignore --stdin -z` call instead of one spawn per file."""
    if not paths:
        return set()
    result = _git("check-ignore", "--stdin", "-z", input="\0".join(paths))
    assert result.returncode in (0, 1), f"check-ignore failed: {result.stderr}"
    return {path for path in result.stdout.split("\0") if path}


def test_role_files_are_tracked_by_git() -> None:
    for path in _roles().values():
        if not path.is_file():
            continue
        relative = path.relative_to(_ROOT).as_posix()
        result = _git("ls-files", "--error-unmatch", relative)
        assert result.returncode == 0, f"{relative}: not tracked by git"


def test_role_files_are_not_git_ignored() -> None:
    """`.qwen/` is ignored wholesale; role files need an explicit exception."""
    for path in _roles().values():
        if not path.is_file():
            continue
        relative = path.relative_to(_ROOT).as_posix()
        returncode = _git_check_ignore(relative)
        assert returncode in (0, 1), f"{relative}: git check-ignore failed with rc={returncode}"
        assert returncode == 1, f"{relative}: expected 'not ignored' (rc=1), got rc={returncode}"


def test_catalog_contains_exactly_the_ten_roles() -> None:
    """A stray file or directory in the catalog is a forgotten role or a leak."""
    entries = list(_AGENTS.iterdir())
    names = {path.name for path in entries}
    expected = {f"{name}.md" for name in _READ_ONLY_ROLES | _WRITE_ROLES | _SCOPED_ROLES}
    assert names == expected, f"unexpected catalog entries: {names - expected}"
    assert not any(path.is_dir() for path in entries), "role catalog must stay flat"


def test_settings_are_still_ignored() -> None:
    """Role files must be committable without committing local secrets."""
    returncode = _git_check_ignore(".qwen/settings.json")
    assert returncode == 0, f".qwen/settings.json must stay ignored (rc={returncode})"


_FANOUT_HEADER = "| # | Аспект | Серьёзность | Файл:строка | Находка | Рекомендация |"
_FANOUT_MARKERS = ("готово", "blocker", "major")


def _fanout_block(body: str) -> str:
    """Text from the fan-out header up to the next heading (item 7)."""
    start = body.find(_FANOUT_HEADER)
    if start == -1:
        return ""
    block = body[start:]
    next_heading = block.find("\n## ")
    return block if next_heading == -1 else block[:next_heading]


def _fanout_problems(body: str) -> list[str]:
    """Contract problems of the fan-out block only, not of the whole role."""
    block = _fanout_block(body)
    problems: list[str] = []
    if not re.search(r"\|[\s:-]*-{3,}[\s:|-]*\|", block):
        problems.append("fan-out table separator missing inside the block")
    if "чисто" not in block:
        problems.append("fan-out 'clean' sentinel missing inside the block")
    for marker in _FANOUT_MARKERS:
        if marker not in block:
            problems.append(f"fan-out verdict marker missing inside the block: {marker}")
    return problems


def _secret_hits(line: str) -> list[str]:
    return _secret_scan.hits(line)


def test_role_files_contain_no_secret_like_strings() -> None:
    """Role files are committed config: a pasted credential is a public leak.

    Word boundaries keep prose such as `task-file` from matching `sk-`.
    """
    problems: list[str] = []
    assert _AGENTS.is_dir(), "role catalog directory is missing"
    role_files = sorted(_AGENTS.glob("*.md"))
    assert len(role_files) == 10, f"expected 10 role files, found {len(role_files)}"
    for path in role_files:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            hits = _secret_hits(line)
            if hits:
                problems.append(f"{path.name}:{number}: secret-like {hits}")
    assert not problems, problems


def test_secret_scanner_flags_every_marker() -> None:
    """Guards the scanner itself: a neutered regex must not pass silently."""
    samples = (
        "key = sk-live0123456789",
        "token ghp_0123456789abcdef",
        "glpat-0123456789abcdef",
        "https://x/?token=abc",
        "PASSWORD=hunter2",
        "client_secret=abc",
        "password: hunter2",
        "api_key: AKIAIOSFODNN7EXAMPLE",
        "Authorization: Bearer abcdefghijklmnop",
        "-----BEGIN RSA PRIVATE KEY-----",
    )
    unmarked = ("task-driven workflow", "secret hygiene checklist", "token budget")
    for sample in samples:
        assert _secret_hits(sample), f"scanner missed {sample!r}"
    for sample in unmarked:
        assert not _secret_hits(sample), f"scanner false-positive on {sample!r}"


# --- TASK-0221: a role that writes, but only inside the race harness --------

_SCOPE_HEADER = "## Разрешённые пути записи"
_WRITE_SCOPE_ALLOWED = {"tests/race/**"}


def _write_scope(body: str) -> set[str]:
    """Backticked paths of the role's declared write scope (machine-readable)."""
    start = body.find(_SCOPE_HEADER)
    if start == -1:
        return set()
    rest = body[start + len(_SCOPE_HEADER) :]
    end = rest.find("\n## ")
    block = rest if end == -1 else rest[:end]
    return {token for token in re.findall(r"`([^`]+)`", block) if "/" in token}


def _scope_problems(scope: set[str]) -> list[str]:
    problems: list[str] = []
    if not scope:
        problems.append("write scope block is missing or empty")
    for path in sorted(scope - _WRITE_SCOPE_ALLOWED):
        problems.append(f"write scope escapes tests/race: {path}")
    return problems


def test_race_hunter_write_scope_is_tests_race_only() -> None:
    """AC1: the one role that writes declares the harness as its whole scope."""
    path = _AGENTS / "race-hunter.md"
    assert path.is_file(), "race-hunter role is missing"
    data, body = _split(path)
    assert {"edit", "write_file"} <= set(data["tools"]), "write tools are required"
    assert data.get("approvalMode") == "plan", "analysis runs in plan; writes need the owner"
    scope = _write_scope(body)
    assert scope == _WRITE_SCOPE_ALLOWED, f"declared scope {sorted(scope)}"
    assert not _scope_problems(scope), _scope_problems(scope)


def test_write_scope_rejects_a_product_path() -> None:
    """AC2 negative: the same parser must fail a role that may edit the product."""
    assert _scope_problems({"backend/app/service.py"}), "backend path accepted as writable"
    mixed = {"tests/race/**", "backend/alembic/versions"}
    assert _scope_problems(mixed), "a mixed scope must be rejected, not trimmed"
    assert _scope_problems(set()), "an empty scope must be rejected"


def test_race_hunter_cannot_read_backend_app() -> None:
    """T3: hypotheses come from the black box (OpenAPI + stand), not from source."""
    data, body = _split(_AGENTS / "race-hunter.md")
    assert "backend/app" in body, "the prohibition itself must be written down"
    assert "tests/race" in body, "the harness path must be named"
    scope = _write_scope(body)
    assert not {path for path in scope if path.startswith(("backend/", "frontend/", "specs/"))}
    assert "web_fetch" not in data["tools"], (
        "black-box role must not mix web_fetch with write tools"
    )


def test_read_only_roles_are_locked_twice() -> None:
    for name in _READ_ONLY_ROLES:
        path = _AGENTS / f"{name}.md"
        if not path.is_file():
            continue
        data, _ = _split(path)
        tools = set(data.get("tools", []))
        assert not tools & _PRIVILEGED_TOOLS, (
            f"{name}: write tools {sorted(tools & _PRIVILEGED_TOOLS)}"
        )
        assert data.get("approvalMode") == "plan", f"{name}: approvalMode must be plan"


def test_write_roles_can_edit_and_write() -> None:
    for name in _WRITE_ROLES:
        path = _AGENTS / f"{name}.md"
        if not path.is_file():
            continue
        data, _ = _split(path)
        tools = set(data.get("tools", []))
        assert {"edit", "write_file"} <= tools, f"{name}: needs edit + write_file"
        assert data.get("approvalMode") in _WRITE_APPROVAL_MODES, (
            f"{name}: approvalMode={data.get('approvalMode')!r} is not allowed for a write role"
        )


def test_output_contract_sections() -> None:
    problems: list[str] = []
    for name, path in _roles().items():
        if not path.is_file():
            continue
        _, body = _split(path)
        for section in ("## Миссия", "## Границы", "## Процесс"):
            if section not in body:
                problems.append(f"{name}: missing {section}")
        if name == "aspect-reviewer":
            if "## Формат ответа" not in body:
                problems.append(f"{name}: missing fan-out response format")
            continue
        contract = _contract_block(body)
        if not contract:
            problems.append(f"{name}: missing {_CONTRACT_HEADER}")
            continue
        missing = [field for field in _COMMON_CONTRACT_FIELDS if f"`{field}`" not in contract]
        missing += [
            field for field in _ROLE_CONTRACT_FIELDS.get(name, ()) if f"`{field}`" not in contract
        ]
        if missing:
            problems.append(f"{name}: contract fields missing {sorted(set(missing))}")
    assert not problems, problems


def test_aspect_reviewer_fanout_compatibility() -> None:
    path = _AGENTS / "aspect-reviewer.md"
    if not path.is_file():
        return
    data, body = _split(path)
    assert data["name"] == "aspect-reviewer"
    assert data.get("approvalMode") == "plan"
    header = "| # | Аспект | Серьёзность | Файл:строка | Находка | Рекомендация |"
    assert header in body, "fan-out table header changed"
    assert not _fanout_problems(body), f"fan-out contract broken: {_fanout_problems(body)}"


def test_roles_stay_small() -> None:
    for name, path in _roles().items():
        if not path.is_file():
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        assert lines <= 120, f"{name}: {lines} lines > 120"


# --- TASK-0205: shared test infrastructure (D1, items 2/7/9/10) ------------

_CANONICAL_COMMANDS = ("python -m pytest", "ruff check backend", "mypy backend/app")
_CONTRACT_TEST_FILES = (
    "backend/tests/test_agent_role_catalog.py",
    "backend/tests/test_public_export_contracts.py",
    "backend/tests/test_version_consistency.py",
    "backend/tests/test_ci_track_config.py",
)


def test_secret_scanner_is_shared_by_both_contract_tests() -> None:
    """One pattern list (D1): the export contract must not carry its own copy."""
    from tests import _secret_scan

    assert any("eyJ" in pattern.pattern for pattern in _secret_scan.SECRET_PATTERNS), (
        "JWT pattern must live in the shared scanner"
    )
    assert _secret_scan.scan_text("token = glpat-0123456789abcdef", origin="x"), (
        "scanner must flag a pasted credential"
    )
    catalog_source = (_ROOT / "backend/tests/test_agent_role_catalog.py").read_text(
        encoding="utf-8"
    )
    export_source = (_ROOT / "backend/tests/test_public_export_contracts.py").read_text(
        encoding="utf-8"
    )
    assert "tests._secret_scan" in catalog_source, "catalog test must import the shared scanner"
    assert "tests._secret_scan" in export_source, "export test must import the shared scanner"
    assert "JWT_PATTERN = re.compile" not in export_source, "export test duplicates the scanner"


def test_check_ignore_uses_one_batched_call() -> None:
    """~10 git spawns per run became one `check-ignore --stdin -z` call."""
    import inspect

    paths = [path.relative_to(_ROOT).as_posix() for path in _roles().values() if path.is_file()]
    paths.append(".qwen/settings.json")
    assert paths, "no paths to check"
    batched = _check_ignore_many(paths)
    expected = {path for path in paths if _git_check_ignore(path) == 0}
    assert batched == expected, f"batched result {batched} != per-file {expected}"
    source = inspect.getsource(_check_ignore_many)
    assert "--stdin" in source and "-z" in source, "helper must use a single NUL-separated call"


def test_fanout_block_helper_is_scoped_to_the_header_block() -> None:
    """Item 7: the separator/sentinel must be checked inside the fan-out block only."""
    header = "| # | Аспект | Серьёзность | Файл:строка | Находка | Рекомендация |"
    good_rows = "| 1 | a | чисто | — | готово | — |\n| 2 | b | major | — | blocker | — |\n"
    verdict_rows = "| 1 | a | major | — | готово | — |\n| 2 | b | minor | — | blocker | — |\n"
    in_block = f"{header}\n|---|---|---|---|---|---|\n{good_rows}## Другой раздел\n| х |\n"
    assert _fanout_problems(in_block) == [], f"unexpected problems: {_fanout_problems(in_block)}"

    separator_only_later = f"{header}\n{good_rows}## Другой раздел\n|---|---|---|---|---|---|\n"
    assert _fanout_problems(separator_only_later), (
        "a separator after the next heading must not satisfy the block"
    )

    sentinel_only_later = (
        f"{header}\n|---|---|---|---|---|---|\n{verdict_rows}## Другой раздел\nчисто\n"
    )
    assert _fanout_problems(sentinel_only_later), (
        "a sentinel after the next heading must not satisfy the block"
    )


def test_qa_engineer_pins_canonical_commands() -> None:
    """Item 9: the roles that run checks name the same commands as CI."""
    for name in ("backend-developer", "qa-engineer"):
        path = _AGENTS / f"{name}.md"
        assert path.is_file(), f"{name} role is missing"
        _, body = _split(path)
        for command in _CANONICAL_COMMANDS:
            assert command in body, f"{name}: missing canonical command {command!r}"


def test_contract_tests_share_one_paths_module() -> None:
    """Item 10: `parents[2]` in several files is one move away from breaking."""
    from tests._paths import ROOT as shared_root

    assert shared_root == _ROOT, "shared ROOT disagrees with the local constant"
    users = [
        rel
        for rel in _CONTRACT_TEST_FILES
        if "tests._paths" in (_ROOT / rel).read_text(encoding="utf-8")
    ]
    assert len(users) >= 4, f"only {users} import tests._paths"
