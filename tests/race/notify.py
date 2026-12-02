"""Telegram notification for the race contour (SPEC-0036; TASK-0220).

A nightly black-box probe that only writes CI artifacts is a probe nobody
reads. The decision *when* to speak is deterministic and lives here — the
same split as ``scripts/perf_notify.py``: confirmed verdicts and a run that
could not happen are news; ``clean`` and ``flake`` are not.

Credentials are not duplicated: the contour uses the bot token and chat id
the perf reports already use (env first, then a 0600 file outside the
repository). Delivery is best-effort — a Telegram outage never changes a
verdict, a report file or an exit code.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import httpx  # noqa: E402

from scripts.perf_notify import TELEGRAM_API, telegram_credentials  # noqa: E402

CONFIRMED_VERDICTS = frozenset({"bug", "probabilistic bug"})
ENV_OUTCOMES = frozenset({"stand_unhealthy", "auth_failed"})
MESSAGE_LIMIT = 3500


def notify_reason(report: dict) -> str | None:
    """Why this run is news, or ``None`` to stay quiet."""
    if report.get("outcome") in ENV_OUTCOMES:
        return "env"
    findings = report.get("findings") or []
    if any(f.get("verdict") in CONFIRMED_VERDICTS for f in findings):
        return "finding"
    return None


def _finding_lines(findings: list[dict[str, Any]]) -> list[str]:
    confirmed = [f for f in findings if f.get("verdict") in CONFIRMED_VERDICTS]
    if not confirmed:
        return ["no confirmed finding — the contour itself did not run"]
    lines: list[str] = []
    for finding in confirmed:
        lines.append(
            f"• {finding.get('class')} {finding.get('endpoint')} — "
            f"{finding.get('verdict')} {finding.get('reproducibility')}, "
            f"{finding.get('severity')}\n"
            f"  {finding.get('oracle')}: {finding.get('detail')}\n"
            f"  repro: {finding.get('repro_path')}"
        )
    return lines


def build_message(report: dict) -> str:
    """One short message: what happened, where, how reproducible, how to rerun."""
    reason = notify_reason(report) or "quiet"
    findings = report.get("findings") or []
    confirmed = sum(1 for f in findings if f.get("verdict") in CONFIRMED_VERDICTS)
    head = (
        f"Race contour · {report.get('profile')} · {report.get('run_id')}\n"
        f"{reason}: confirmed {confirmed} of {len(findings)} hypotheses"
    )
    if report.get("outcome"):
        head += f" (outcome: {report['outcome']})"
    if reason == "env":
        head += f"\nstand: {report.get('base_url', '?')} — probes did not run"
    tail = (
        "\n\nfindings.json + repro.sh are in tests/race/results/"
        f"{report.get('run_id')}/ (gate or hunt artifacts)."
    )
    return ("\n".join([head, *_finding_lines(findings)]) + tail)[:MESSAGE_LIMIT]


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
                data={"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"},
            )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        print(f"event=race_notify failed channel=telegram reason={exc}")
        return "failed"
    return "sent"


def notify_report(
    report: dict,
    credentials: tuple[str, str] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> str:
    """Decide, compose and deliver. Returns the delivery status."""
    reason = notify_reason(report)
    if reason is None:
        print(f"event=race_notify skipped run={report.get('run_id')} reason=not_news")
        return "skipped"
    status = send_message(build_message(report), credentials, transport)
    print(f"event=race_notify run={report.get('run_id')} reason={reason} status={status}")
    return status
