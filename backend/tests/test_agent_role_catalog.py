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

_ROOT = Path(__file__).resolve().parents[2]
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
_READ_TOOLS = {
    "read_file",
    "grep_search",
    "glob",
    "list_directory",
    "web_fetch",
    "todo_write",
}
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
    return {name: _AGENTS / f"{name}.md" for name in _READ_ONLY_ROLES | _WRITE_ROLES}


def test_all_nine_roles_exist() -> None:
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
    expected = (_READ_ONLY_ROLES | _WRITE_ROLES) - {"aspect-reviewer"}
    assert set(_ROLE_CONTRACT_FIELDS) == expected


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    """Every git call carries safe.directory: the CI container UID differs."""
    return subprocess.run(
        ["git", "-c", "safe.directory=*", *args],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


def _git_check_ignore(relative: str) -> int:
    return _git("check-ignore", "-q", relative).returncode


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


def test_catalog_contains_exactly_the_nine_roles() -> None:
    """A stray file or directory in the catalog is a forgotten role or a leak."""
    entries = list(_AGENTS.iterdir())
    names = {path.name for path in entries}
    expected = {f"{name}.md" for name in _READ_ONLY_ROLES | _WRITE_ROLES}
    assert names == expected, f"unexpected catalog entries: {names - expected}"
    assert not any(path.is_dir() for path in entries), "role catalog must stay flat"


def test_settings_are_still_ignored() -> None:
    """Role files must be committable without committing local secrets."""
    returncode = _git_check_ignore(".qwen/settings.json")
    assert returncode == 0, f".qwen/settings.json must stay ignored (rc={returncode})"


_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{8,}"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{8,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)[A-Za-z0-9_]*(?:token|password|passwd|secret|api[_-]?key|credential)\s*[:=]"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{12,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)


def _secret_hits(line: str) -> list[str]:
    return [pattern.pattern for pattern in _SECRET_PATTERNS if pattern.search(line)]


def test_role_files_contain_no_secret_like_strings() -> None:
    """Role files are committed config: a pasted credential is a public leak.

    Word boundaries keep prose such as `task-file` from matching `sk-`.
    """
    problems: list[str] = []
    assert _AGENTS.is_dir(), "role catalog directory is missing"
    role_files = sorted(_AGENTS.glob("*.md"))
    assert len(role_files) == 9, f"expected 9 role files, found {len(role_files)}"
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
    assert re.search(r"\|[\s:-]*-{3,}[\s:|-]*\|", body), "fan-out table separator missing"
    assert "чисто" in body, "fan-out 'clean' sentinel missing"
    for marker in ("готово", "blocker", "major"):
        assert marker in body, f"fan-out verdict marker missing: {marker}"


def test_roles_stay_small() -> None:
    for name, path in _roles().items():
        if not path.is_file():
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        assert lines <= 120, f"{name}: {lines} lines > 120"
