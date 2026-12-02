"""GitLab issues for race findings (TASK-0295).

A Telegram message is a nudge; the issue is the durable record the owner can
hand to an agent by number. Everything a fix needs lives in it: expected vs
observed, the exact repro command, the evidence table, the app-log tail, the
build (branch/commit/pipeline) and the raw artifacts as uploads.

One open issue per fingerprint (D3): a nightly finding must not become a
stream of duplicates, so a repeat run adds a note instead.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from race import explain

DEFAULT_URL = "http://gitlab.local:8929"
DEFAULT_PROJECT_ID = "10"
DEFAULT_ASSIGNEE = 4
DEFAULT_MENTION = "@dmitry.kovalchuk"
LABELS = "race-finding,race"
MAX_LOG_LINES = 200


@dataclass(frozen=True)
class IssueRef:
    iid: int
    url: str
    created: bool


class GitLab:
    """Thin REST wrapper; `transport` exists for tests (httpx.MockTransport)."""

    def __init__(
        self,
        base_url: str,
        token: str,
        project: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._project = project
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"PRIVATE-TOKEN": token},
            transport=transport,
            timeout=30.0,
        )

    def close(self) -> None:
        self._client.close()

    def _project_path(self) -> str:
        return f"/api/v4/projects/{self._project}"

    def path(self) -> str:
        """Public project path, for callers that build endpoints themselves."""
        return self._project_path()

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = self._client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    def post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = self._client.post(path, json=payload)
        response.raise_for_status()
        return response.json()

    def upload(self, path: Path) -> str | None:
        """Upload one artifact, return its markdown link (best-effort)."""
        if not path.is_file():
            return None
        response = self._client.post(
            f"{self._project_path()}/uploads",
            files={"file": (path.name, path.read_bytes(), "application/octet-stream")},
        )
        response.raise_for_status()
        data = response.json()
        return str(data.get("markdown") or f"[{path.name}]({data.get('url', '')})")


def from_env(transport: httpx.BaseTransport | None = None) -> GitLab | None:
    """Build the client from the environment, or ``None`` when unconfigured."""
    token = (os.environ.get("GITLAB_TOKEN") or "").strip()
    if not token:
        return None
    url = (os.environ.get("GITLAB_URL") or os.environ.get("CI_SERVER_URL") or DEFAULT_URL).strip()
    project = (
        os.environ.get("GITLAB_PROJECT_ID") or os.environ.get("CI_PROJECT_ID") or DEFAULT_PROJECT_ID
    ).strip()
    return GitLab(url, token, project, transport)


def _marker(fingerprint: str) -> str:
    return f"<!-- race-fingerprint:{fingerprint} -->"


def _context(report: dict[str, Any]) -> dict[str, str]:
    return dict(report.get("context") or {})


def _build_line(report: dict[str, Any]) -> str:
    context = _context(report)
    parts = []
    if context.get("branch"):
        parts.append(str(context["branch"]))
    if context.get("commit"):
        parts.append(f"`{str(context['commit'])[:8]}`")
    if context.get("pipeline_id"):
        parts.append(f"пайплайн #{context['pipeline_id']}")
    return " · ".join(parts) or "локальный прогон"


def _repro_command(finding: dict[str, Any]) -> str:
    """The command a human (or an agent) can paste to see the defect again."""
    repro = Path(finding.get("repro_path") or "")
    if not repro.is_file():
        return f"python tests/race/runner.py --profile nightly --only {finding.get('probe', '<id>')} --report"
    lines = [
        line.strip().rstrip("\\").strip()
        for line in repro.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    return " ".join(lines) or "python tests/race/runner.py --profile nightly --report"


def _log_section(app_log: Path | None) -> str:
    if app_log is None or not app_log.is_file():
        return (
            "## Логи приложения\n\n"
            "Лог не приложен: шаг уведомления запускался без `RACE_APP_LOG` "
            "(ручной прогон) или логи не сохранились.\n"
        )
    lines = app_log.read_text(encoding="utf-8", errors="replace").splitlines()
    tail = "\n".join(lines[-MAX_LOG_LINES:])
    return (
        "## Логи приложения\n\n"
        f"<details><summary>хвост лога app ({min(len(lines), MAX_LOG_LINES)} "
        f"из {len(lines)} строк)</summary>\n\n"
        f"```\n{tail}\n```\n\n"
        "</details>\n"
    )


def build_description(
    report: dict[str, Any],
    finding: dict[str, Any],
    *,
    links: list[str],
    app_log: Path | None,
) -> str:
    fingerprint = str(finding.get("fingerprint", ""))
    mention = os.environ.get("RACE_ISSUE_MENTION", DEFAULT_MENTION)
    reproduce = "\n".join(f"- {link}" for link in links) or "- артефакты в job-е"
    return f"""{_marker(fingerprint)}

## Что сломано

**{explain.headline(finding)}.** {explain.what_happened(finding)}

{explain.why_it_matters(finding)}

## Как воспроизвести

```bash
{_repro_command(finding)}
```

Скрипт и отчёт приложены к issue и лежат в артефактах джоба.

## Что показывают замеры

| Поле | Значение |
|---|---|
| Класс · область | `{finding.get("class")}` · `{finding.get("area")}` |
| Endpoint | `{finding.get("endpoint")}` |
| Оракул | `{finding.get("oracle")}` |
| Вердикт | `{finding.get("verdict")}` ({finding.get("reproducibility")}) |
| Severity | `{finding.get("severity")}` |
| Провокация | {finding.get("provocation") or "—"} |
| Ожидали | {finding.get("expected") or "—"} |
| Увидели | {finding.get("detail")} |
| Прогон | `{report.get("run_id")}` ({report.get("profile")}) |
| Сборка | {_build_line(report)} |

{_log_section(app_log)}
## Что делать

- [ ] воспроизвести пробу на свежей сборке (команда выше)
- [ ] найти обработчик, который обслуживает `{finding.get("endpoint")}`
- [ ] сделать операцию атомарной и вернуть контрактный код
- [ ] добавить регресс-тест (red → green), как в TASK-0227/0293/0294
- [ ] прогнать `python tests/race/runner.py --profile nightly --only <id> --report` — должно быть clean

{explain.how_to_fix(finding)}

## Ссылки

{reproduce}
- Job: {_context(report).get("job_url") or "—"}

{fingerprint and f"fingerprint: `{fingerprint}` · "}{mention} — issue создан автоматически контуром гонок (SPEC-0036).
"""


def find_open_issue(gitlab: GitLab, fingerprint: str) -> dict[str, Any] | None:
    issues = gitlab.get_json(
        f"{gitlab.path()}/issues",
        {"state": "opened", "labels": "race-finding", "search": fingerprint, "per_page": 20},
    )
    marker = _marker(fingerprint)
    for issue in issues if isinstance(issues, list) else []:
        if marker in str(issue.get("description") or ""):
            return issue
    return None


def _note_body(report: dict[str, Any], finding: dict[str, Any]) -> str:
    return (
        "## Снова воспроизвелось\n\n"
        f"{explain.evidence_line(finding)}\n\n"
        f"Сборка: {_build_line(report)} · прогон `{report.get('run_id')}`.\n"
        f"Job: {_context(report).get('job_url') or '—'}\n"
    )


def file_finding(
    gitlab: GitLab,
    report: dict[str, Any],
    finding: dict[str, Any],
    *,
    app_log: Path | None = None,
    run_dir: Path | None = None,
) -> IssueRef:
    """Create the issue for this fingerprint, or add a note to the open one."""
    fingerprint = str(finding.get("fingerprint", ""))
    links: list[str] = []
    for path in (
        Path(finding.get("repro_path") or ""),
        (run_dir / "findings.json") if run_dir else None,
        app_log,
    ):
        if path is None:
            continue
        try:
            link = gitlab.upload(Path(path))
        except httpx.HTTPError:
            link = None
        if link:
            links.append(link)

    existing = find_open_issue(gitlab, fingerprint)
    if existing is not None:
        iid = int(existing["iid"])
        gitlab.post_json(
            f"{gitlab.path()}/issues/{iid}/notes", {"body": _note_body(report, finding)}
        )
        return IssueRef(iid=iid, url=str(existing.get("web_url", "")), created=False)

    title = f"[race] {explain.headline(finding)} — {finding.get('class')} {finding.get('endpoint')}"
    payload: dict[str, Any] = {
        "title": title[:250],
        "description": build_description(report, finding, links=links, app_log=app_log),
        "labels": LABELS,
    }
    assignee = os.environ.get("RACE_ISSUE_ASSIGNEE", str(DEFAULT_ASSIGNEE)).strip()
    if assignee.isdigit():
        payload["assignee_ids"] = [int(assignee)]
    issue = gitlab.post_json(f"{gitlab.path()}/issues", payload)
    return IssueRef(iid=int(issue["iid"]), url=str(issue.get("web_url", "")), created=True)
