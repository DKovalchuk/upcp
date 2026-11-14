"""Perf review alerting: report file, GitLab issue, Telegram digest (TASK-0226).

The model writes prose; every trigger decision and every outbound mutation
lives here so that a re-run is reproducible and costs nothing.

Triggers (deterministic):

- ``verdict == "regressed"``;
- a regression key ``scenario|metric`` absent from the previous processed run.

Delivery is best-effort and happens after the assessment notes are published,
so a Telegram outage never eats an assessment.
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import httpx

ALERT_SCHEMA = "upcp-perf-alert/v1"
CAPTION_LIMIT = 1024
ISSUE_ROWS = 10
TELEGRAM_API = "https://api.telegram.org"
CREDENTIALS_FILE = Path.home() / ".config" / "upcp" / "perf-review.env"
DEFAULT_ASSIGNEE = 4
DEFAULT_MENTION = "@dmitry.kovalchuk"

# Tests inject a MockTransport here; production leaves it None.
TELEGRAM_TRANSPORT: httpx.BaseTransport | None = None


def regression_keys(verdict: dict) -> list[str]:
    """``scenario|metric`` for every ``regressed`` delta, in artifact order."""
    return [
        f"{delta.get('scenario')}|{delta.get('metric')}"
        for delta in verdict.get("deltas") or []
        if delta.get("status") == "regressed"
    ]


def evaluate(pack: dict, state: dict) -> dict | None:
    """Return an alert record, or ``None`` when the run is not news."""
    verdict = pack.get("verdict") or {}
    all_keys = regression_keys(verdict)
    previous = list(state.get("regression_keys") or [])
    same_profile = state.get("regression_profile") == pack.get("profile")

    if not previous:
        new_keys: list[str] = []
    elif not same_profile:
        new_keys = list(all_keys)
    else:
        new_keys = [key for key in all_keys if key not in previous]

    reasons = []
    if verdict.get("verdict") == "regressed":
        reasons.append("verdict_regressed")
    if new_keys:
        reasons.append("new_regression")
    if not reasons:
        return None
    return {
        "schema": ALERT_SCHEMA,
        "all_keys": all_keys,
        "new_keys": new_keys,
        "reasons": reasons,
        "previous_pipeline_id": state.get("regression_pipeline_id"),
    }


def build_caption(pipeline_id: int, verdict: dict, alert: dict) -> str:
    keys = alert.get("new_keys") or alert.get("all_keys") or ["—"]
    caption = (
        f"Perf · pipeline #{pipeline_id}: {verdict.get('verdict')} · "
        f"новых регрессий: {len(alert.get('new_keys') or [])} · {keys[0]}"
    )
    return caption[:CAPTION_LIMIT]


def telegram_credentials(
    environ: dict | None = None, path: Path | None = None
) -> tuple[str, str] | None:
    """Env first, then a 0600 ``KEY=VALUE`` file outside the repository."""
    env = os.environ if environ is None else environ
    token = (env.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (env.get("TELEGRAM_CHAT_ID") or "").strip()
    if token and chat_id:
        return token, chat_id

    credentials = Path(path or CREDENTIALS_FILE)
    if not credentials.is_file():
        return None
    if credentials.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        print(f"event=perf_notify skipped reason=credentials_file_permissions path={credentials}")
        return None
    values: dict[str, str] = {}
    for line in credentials.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    token = values.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = values.get("TELEGRAM_CHAT_ID", "")
    return (token, chat_id) if token and chat_id else None


def send_telegram(
    creds: tuple[str, str],
    caption: str,
    document: Path,
    transport: httpx.BaseTransport | None = None,
) -> int:
    """Send the report as a document; plain caption (no parse_mode)."""
    token, chat_id = creds
    with httpx.Client(transport=transport or TELEGRAM_TRANSPORT, timeout=30.0) as client:
        response = client.post(
            f"{TELEGRAM_API}/bot{token}/sendDocument",
            data={"chat_id": chat_id, "caption": caption},
            files={"document": (document.name, document.read_bytes(), "text/markdown")},
        )
    response.raise_for_status()
    return response.status_code


def _issue_body(
    pipeline_id: int, verdict: dict, alert: dict, pipeline_url: str, journal_iid: int | None
) -> str:
    deltas = {f"{d.get('scenario')}|{d.get('metric')}": d for d in verdict.get("deltas") or []}
    rows = []
    for key in (alert.get("new_keys") or alert.get("all_keys"))[:ISSUE_ROWS]:
        delta = deltas.get(key, {})
        scenario, _, metric = key.partition("|")
        change = delta.get("change_pct", 0.0)
        rows.append(f"| {scenario} | {metric} | {change:+.1f} % |")
    table = "\n".join(rows) or "| — | — | — |"
    mention = os.environ.get("PERF_ALERT_MENTION", DEFAULT_MENTION)
    journal = f"#{journal_iid}" if journal_iid else "—"
    return (
        f"## Perf regression — pipeline #{pipeline_id}\n\n"
        f"**Verdict:** `{verdict.get('verdict')}` · "
        f"**reasons:** {', '.join(alert['reasons'])}\n"
        f"**New regressions:** {len(alert['new_keys'])} of {len(alert['all_keys'])}\n\n"
        "| Scenario | Metric | Δ% |\n|----------|--------|----|\n"
        f"{table}\n\n"
        f"- Pipeline: {pipeline_url}\n"
        f"- Journal: {journal}\n"
        f"- Report: attached in Telegram (`.md`)\n\n"
        f"{mention} — сводка и файл отчёта отправлены в Telegram.\n\n"
        "_Automated by perf-review (TASK-0226); numbers from `perf-verdict.json`._\n"
    )


def ensure_alert_issue(
    client,
    project: str,
    pipeline_id: int,
    verdict: dict,
    alert: dict,
    pipeline_url: str,
    journal_iid: int | None = None,
) -> int:
    assignee = int(os.environ.get("PERF_ALERT_ASSIGNEE", DEFAULT_ASSIGNEE))
    payload = {
        "title": f"Perf regression — pipeline #{pipeline_id}",
        "labels": "perf,perf-alert",
        "assignee_ids": [assignee],
        "description": _issue_body(pipeline_id, verdict, alert, pipeline_url, journal_iid),
    }
    issue = client.post_json(f"/api/v4/projects/{project}/issues", payload)
    return int(issue.get("iid") or 0)


def deliver(
    client,
    project: str,
    pack: dict,
    state: dict,
    report_path: Path,
    *,
    environ: dict | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    pipeline_id = int(pack["pipeline_id"])
    outcome = {
        "schema": ALERT_SCHEMA,
        "alert": False,
        "reasons": [],
        "new_keys": [],
        "gitlab": "skipped",
        "telegram": "skipped",
    }

    recorded = (state.get("alerts") or {}).get(str(pipeline_id))
    if recorded:
        outcome.update(
            alert=True,
            reasons=recorded.get("reasons", []),
            new_keys=recorded.get("new_keys", []),
            gitlab=recorded.get("gitlab", "skipped"),
            telegram=recorded.get("telegram", "skipped"),
        )
        print(f"event=perf_notify skipped pipeline={pipeline_id} reason=already_notified")
        return outcome

    alert = evaluate(pack, state)
    if alert is None:
        return outcome
    outcome.update(alert=True, reasons=alert["reasons"], new_keys=alert["new_keys"])

    verdict = pack.get("verdict") or {}
    try:
        iid = ensure_alert_issue(
            client,
            project,
            pipeline_id,
            verdict,
            alert,
            pack.get("pipeline_url", ""),
            state.get("journal_issue_iid"),
        )
        outcome["gitlab"] = f"issue:{iid}"
    except httpx.HTTPError as exc:
        outcome["gitlab"] = "failed"
        print(f"event=perf_notify failed pipeline={pipeline_id} channel=gitlab reason={exc}")

    creds = telegram_credentials(environ)
    if not creds:
        print(f"event=perf_notify skipped pipeline={pipeline_id} reason=telegram_not_configured")
        return outcome
    try:
        send_telegram(creds, build_caption(pipeline_id, verdict, alert), report_path, transport)
        outcome["telegram"] = "sent"
    except httpx.HTTPError as exc:
        outcome["telegram"] = "failed"
        print(f"event=perf_notify failed pipeline={pipeline_id} channel=telegram reason={exc}")
    return outcome


def remember(state: dict, pack: dict, outcome: dict) -> None:
    """Update the comparison baseline and the dedup record."""
    pipeline_id = int(pack["pipeline_id"])
    verdict = pack.get("verdict") or {}
    state["regression_keys"] = regression_keys(verdict)
    state["regression_profile"] = pack.get("profile")
    state["regression_pipeline_id"] = pipeline_id
    if outcome.get("alert"):
        state.setdefault("alerts", {})[str(pipeline_id)] = {
            "verdict": verdict.get("verdict"),
            "reasons": outcome["reasons"],
            "new_keys": outcome["new_keys"],
            "gitlab": outcome["gitlab"],
            "telegram": outcome["telegram"],
        }


def _load_pack(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None


def handle_publish(
    client,
    project: str,
    pipeline_id: int,
    text: str,
    state: dict,
    state_dir: Path,
    pack_path: Path | None = None,
) -> dict:
    """Write the report file, then notify if this run is news."""
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    report_path = state_dir / f"pipeline-{pipeline_id}.report.md"
    report_path.write_text(text)

    pack = _load_pack(pack_path or state_dir / f"pipeline-{pipeline_id}.json")
    if not pack:
        print(f"event=perf_notify skipped pipeline={pipeline_id} reason=no_pack")
        return {
            "alert": False,
            "reasons": [],
            "new_keys": [],
            "gitlab": "skipped",
            "telegram": "skipped",
        }
    outcome = deliver(client, project, pack, state, report_path)
    remember(state, pack, outcome)
    print(
        f"event=perf_notify pipeline={pipeline_id} alert={str(outcome['alert']).lower()} "
        f"reasons={','.join(outcome['reasons']) or '-'} "
        f"gitlab={outcome['gitlab']} telegram={outcome['telegram']}"
    )
    return outcome
