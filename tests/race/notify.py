"""Owner notifications for the race contour (SPEC-0036; TASK-0220/0295).

Two channels, one source of truth (`findings.json`):

- a GitLab issue — the durable record with everything a fix needs; the owner
  hands its number to an agent (TASK-0295);
- a Telegram message — a short, human heads-up for someone who is *not* in
  the run: what happened, why it matters, and the issue number.

The decision *when* to speak is deterministic (confirmed verdict, or a run
that could not happen); `clean` and `flake` stay silent. Delivery is
best-effort: neither channel can change a verdict or an exit code.

Credentials are not duplicated: Telegram env first (``TELEGRAM_BOT_TOKEN`` /
``TELEGRAM_CHAT_ID``), then the perf bot's 0600 file outside the repository;
GitLab uses ``GITLAB_TOKEN`` with ``GITLAB_URL``/``GITLAB_PROJECT_ID``
fallbacks to the CI-provided values.
"""

from __future__ import annotations

import html
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import httpx  # noqa: E402

from race import explain  # noqa: E402
from race.gitlab import IssueRef, file_finding, from_env  # noqa: E402
from scripts.perf_notify import TELEGRAM_API, telegram_credentials  # noqa: E402

CONFIRMED_VERDICTS = frozenset({"bug", "probabilistic bug"})
ENV_OUTCOMES = frozenset({"stand_unhealthy", "auth_failed", "budget_exhausted"})
MESSAGE_LIMIT = 3500


def notify_reason(report: dict) -> str | None:
    """Why this run is news, or ``None`` to stay quiet.

    A finding outranks an incomplete run: if the budget ran out after a
    confirmed defect, the owner must still get the issue, with a note that
    the rest was not checked.
    """
    findings = report.get("findings") or []
    if any(f.get("verdict") in CONFIRMED_VERDICTS for f in findings):
        return "finding"
    if report.get("outcome") in ENV_OUTCOMES:
        return "env"
    return None


def _build_line(report: dict) -> str:
    context = report.get("context") or {}
    parts = []
    if context.get("branch"):
        parts.append(html.escape(str(context["branch"])))
    if context.get("commit"):
        parts.append(f"<code>{html.escape(str(context['commit'])[:8])}</code>")
    if context.get("pipeline_id"):
        parts.append(f"пайплайн #{html.escape(str(context['pipeline_id']))}")
    return " · ".join(parts) or "локальный прогон"


def _issue_line(issue: IssueRef | None) -> str:
    if issue is None:
        return "<b>Issue:</b> не создан (нет GITLAB_TOKEN или API недоступен)."
    link = f'<a href="{html.escape(issue.url)}">#{issue.iid}</a>' if issue.url else f"#{issue.iid}"
    tail = (
        " — там логи, команда воспроизведения и что чинить."
        if issue.created
        else " — он уже был, добавил туда новый прогон."
    )
    return f"<b>Issue:</b> {link}{tail}"


def _finding_message(report: dict, finding: dict, issue: IssueRef | None) -> str:
    headline = html.escape(explain.headline(finding))
    endpoint = html.escape(str(finding.get("endpoint", "")))
    reproduced = "стабильно" if finding.get("verdict") == "bug" else "не всегда"
    return (
        f"🏁 <b>Контур гонок нашёл дефект</b>\n\n"
        f"<b>{headline}</b>\n"
        f"{html.escape(explain.what_happened(finding))}\n\n"
        f"<b>Чем это плохо.</b> {html.escape(explain.why_it_matters(finding))}\n\n"
        f"<b>Что замерили:</b> {html.escape(str(finding.get('reproducibility', '?')))} "
        f"повторов (воспроизводится {reproduced}), класс "
        f"{html.escape(str(finding.get('class')))}, оракул "
        f"{html.escape(str(finding.get('oracle')))}\n"
        f"<b>Где:</b> <code>{endpoint}</code>\n"
        f"{_issue_line(issue)}\n"
        f"<b>Сборка:</b> {_build_line(report)}\n\n"
        f"<i>Действий от вас не требуется: issue — это рабочая карточка, "
        f"её номер можно сразу отдать агенту.</i>"
    )


def _env_message(report: dict) -> str:
    stand = html.escape(str(report.get("base_url") or "стенд контура"))
    skipped = report.get("skipped_hypotheses") or []
    partial = f"\n<b>Не проверено:</b> {len(skipped)} гипотез(ы)." if skipped else ""
    return (
        f"⚠️ <b>Контур гонок не смог отработать полностью</b>\n\n"
        f"{html.escape(explain.env_explanation(report))}\n\n"
        f"<b>Где:</b> <code>{stand}</code>\n"
        f"<b>Профиль:</b> {html.escape(str(report.get('profile')))}, "
        f"прогон {html.escape(str(report.get('run_id')))}\n"
        f"<b>Сборка:</b> {_build_line(report)}{partial}\n\n"
        f"<i>Issue не создавался: это не дефект продукта.</i>"
    )


def build_message(report: dict, issue: IssueRef | None = None) -> str:
    """One short HTML message: what happened, why it matters, where the issue is."""
    confirmed = [
        f for f in (report.get("findings") or []) if f.get("verdict") in CONFIRMED_VERDICTS
    ]
    if notify_reason(report) == "env" or not confirmed:
        text = _env_message(report)
    else:
        text = _finding_message(report, confirmed[0], issue)
        if len(confirmed) > 1:
            text += f"\n\n<i>И ещё находок: {len(confirmed) - 1} (все — в findings.json).</i>"
        skipped = report.get("skipped_hypotheses") or []
        if skipped:
            text += (
                f"\n<i>Прогон не дошёл до {len(skipped)} гипотез(ы): "
                f"цифры частичные, но находка настоящая.</i>"
            )
    return text[:MESSAGE_LIMIT]


def send_message(
    text: str,
    credentials: tuple[str, str] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> str:
    """``sent`` / ``skipped`` (no credentials) / ``failed`` (transport).

    ``credentials`` is a sentinel: ``None`` means "read the configured bot",
    while an explicit empty tuple (tests, opt-out) never falls through to the
    real chat.
    """
    creds = telegram_credentials() if credentials is None else credentials
    if not creds:
        return "skipped"
    token, chat_id = creds
    try:
        with httpx.Client(transport=transport, timeout=20.0) as client:
            response = client.post(
                f"{TELEGRAM_API}/bot{token}/sendMessage",
                data={
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": "true",
                },
            )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        print(f"event=race_notify failed channel=telegram reason={exc}")
        return "failed"
    return "sent"


def _file_issues(
    report: dict,
    findings: list[dict[str, Any]],
    *,
    run_dir: Path | None,
    app_log: Path | None,
    gitlab,
) -> IssueRef | None:
    if gitlab is None or not findings:
        return None
    issue: IssueRef | None = None
    for finding in findings:
        try:
            ref = file_finding(gitlab, report, finding, app_log=app_log, run_dir=run_dir)
        except Exception as exc:  # noqa: BLE001 — the issue is best-effort too
            print(f"event=race_notify failed channel=gitlab reason={exc}")
            return issue
        issue = issue or ref
        if ref.created:
            print(
                f"event=race_issue created iid={ref.iid} fingerprint={finding.get('fingerprint')}"
            )
        else:
            print(f"event=race_issue noted iid={ref.iid} fingerprint={finding.get('fingerprint')}")
    return issue


def notify_report(
    report: dict,
    *,
    run_dir: Path | None = None,
    app_log: Path | None = None,
    credentials: tuple[str, str] | None = None,
    transport: httpx.BaseTransport | None = None,
    gitlab=None,
) -> dict[str, Any]:
    """Decide, file the issue, and deliver the message. Never raises."""
    reason = notify_reason(report)
    outcome: dict[str, Any] = {"reason": reason, "telegram": "skipped", "issue": "skipped"}
    if reason is None:
        print(f"event=race_notify skipped run={report.get('run_id')} reason=not_news")
        return outcome

    confirmed = [
        f for f in (report.get("findings") or []) if f.get("verdict") in CONFIRMED_VERDICTS
    ]
    issue: IssueRef | None = None
    if reason == "finding":
        client = gitlab if gitlab is not None else from_env()
        issue = _file_issues(report, confirmed, run_dir=run_dir, app_log=app_log, gitlab=client)
        outcome["issue"] = "failed" if issue is None else ("created" if issue.created else "noted")
        if issue is not None:
            outcome["issue_iid"] = issue.iid

    outcome["telegram"] = send_message(build_message(report, issue), credentials, transport)
    print(
        f"event=race_notify run={report.get('run_id')} reason={reason} "
        f"issue={outcome['issue']} telegram={outcome['telegram']}"
    )
    return outcome
