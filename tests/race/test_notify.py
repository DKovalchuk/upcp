"""Contract of the contour's Telegram notification (TASK-0220).

The contour must speak only about news: a confirmed finding or a run that
could not happen. `clean` and `flake` stay silent, missing credentials are a
skip (local runs without a bot), and a Telegram outage never turns into an
exception — the verdict is decided by oracles, not by the messenger.
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race import notify  # noqa: E402

CREDS = ("123:abc", "42")

FINDING = {
    "class": "T6",
    "endpoint": "/api/v1/tasks/{task_id}/claim",
    "oracle": "O5",
    "verdict": "probabilistic bug",
    "reproducibility": "3/5",
    "severity": "high",
    "detail": "O5: 2 winners among 8",
    "repro_path": "tests/race/results/run/delivery-t6-repro.sh",
}


def _report(findings: list[dict], outcome: str = "ran") -> dict:
    return {
        "run_id": "20261202T010000Z-nightly",
        "profile": "nightly",
        "outcome": outcome,
        "base_url": "http://localhost:38085",
        "findings": findings,
    }


def test_a_clean_run_stays_silent() -> None:
    report = _report([{**FINDING, "verdict": "clean"}])
    assert notify.notify_reason(report) is None
    assert notify.notify_report(report, CREDS) == "skipped"


def test_a_flake_is_not_news() -> None:
    report = _report([{**FINDING, "verdict": "flake"}])
    assert notify.notify_reason(report) is None


def test_a_confirmed_finding_is_news() -> None:
    report = _report([FINDING])
    assert notify.notify_reason(report) == "finding"
    message = notify.build_message(report)
    for token in ("T6", "/claim", "probabilistic bug", "3/5", FINDING["repro_path"]):
        assert token in message


def test_a_run_that_could_not_happen_is_news() -> None:
    report = _report([], outcome="stand_unhealthy")
    assert notify.notify_reason(report) == "env"
    assert "38085" in notify.build_message(report)


def test_missing_credentials_skip_instead_of_raising() -> None:
    assert notify.send_message("text", credentials=()) == "skipped"


def test_the_message_goes_to_the_configured_chat() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/bot123:abc/sendMessage"
        payload = httpx.QueryParams(request.content.decode())
        seen.update(payload)
        return httpx.Response(200, json={"ok": True})

    status = notify.send_message("hello", CREDS, httpx.MockTransport(handler))
    assert status == "sent"
    assert seen["chat_id"] == "42"
    assert seen["text"] == "hello"


def test_a_telegram_outage_is_reported_not_raised() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"ok": False})

    assert notify.send_message("hello", CREDS, httpx.MockTransport(handler)) == "failed"


def test_an_unhealthy_run_notifies_and_keeps_exit_2(tmp_path, monkeypatch) -> None:
    """The runner path end-to-end: report → decision → notify, exit code intact."""
    import json

    from race import runner

    monkeypatch.setattr(runner, "RESULTS_ROOT", tmp_path)
    monkeypatch.setenv("RACE_BASE_URL", "http://localhost:1")
    monkeypatch.setattr(notify, "telegram_credentials", lambda *a, **k: None)

    assert runner.main(["--profile", "smoke", "--report", "--notify"]) == 2
    report = json.loads(next(tmp_path.glob("*/findings.json")).read_text())
    assert report["outcome"] == "stand_unhealthy"
    assert notify.notify_reason(report) == "env"
