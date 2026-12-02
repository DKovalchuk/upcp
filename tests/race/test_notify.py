"""Contract of the contour's owner notifications (TASK-0220 / TASK-0295).

The message is for someone who is not in the run: plain words, HTML
formatting, and the issue number that carries the details. Silence is the
default: `clean` and `flake` are not news. Delivery is best-effort — a
Telegram or GitLab outage never changes a verdict or an exit code.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race import notify  # noqa: E402
from race.gitlab import IssueRef  # noqa: E402

CREDS = ("123:abc", "42")
ISSUE = IssueRef(iid=185, url="http://gitlab.local:8929/-/issues/185", created=True)

FINDING = {
    "class": "T6",
    "endpoint": "/api/v1/tasks/{task_id}/claim",
    "oracle": "O5",
    "verdict": "probabilistic bug",
    "reproducibility": "4/5",
    "severity": "high",
    "detail": "O5: 4 server error(s) instead of a conflict ([500])",
    "repro_path": "tests/race/results/run/delivery-t6-repro.sh",
}


def _report(findings: list[dict], outcome: str = "ran") -> dict:
    return {
        "run_id": "20261202T141834Z-nightly",
        "profile": "nightly",
        "outcome": outcome,
        "base_url": "http://localhost:38085",
        "context": {"branch": "develop", "commit": "342ff4e1c0ffee", "pipeline_id": "753"},
        "findings": findings,
    }


def test_a_clean_run_stays_silent() -> None:
    report = _report([{**FINDING, "verdict": "clean"}])
    assert notify.notify_reason(report) is None
    assert notify.notify_report(report, credentials=())["telegram"] == "skipped"


def test_a_flake_is_not_news() -> None:
    report = _report([{**FINDING, "verdict": "flake"}])
    assert notify.notify_reason(report) is None


def test_the_message_explains_itself_in_plain_words() -> None:
    report = _report([FINDING])
    message = notify.build_message(report, ISSUE)

    assert "🏁" in message and "<b>" in message, "Telegram HTML is the medium"
    assert "Одну задачу забрали сразу несколько агентов" in message
    assert "Чем это плохо" in message
    assert "4/5 повторов" in message
    assert "<code>/api/v1/tasks/{task_id}/claim</code>" in message
    assert f'href="{ISSUE.url}"' in message and "#185" in message
    assert "develop" in message and "342ff4e1" in message


def test_dynamic_text_is_html_escaped() -> None:
    report = _report([{**FINDING, "endpoint": "/x/<script>alert(1)</script>"}])
    message = notify.build_message(report, ISSUE)
    assert "<script>" not in message
    assert "&lt;script&gt;" in message


def test_an_env_run_speaks_but_files_no_issue() -> None:
    report = _report([], outcome="stand_unhealthy")
    assert notify.notify_reason(report) == "env"
    message = notify.build_message(report)
    assert "не смог отработать" in message
    assert "38085" in message
    assert "Issue не создавался" in message


def test_missing_credentials_skip_instead_of_raising() -> None:
    assert notify.send_message("text", credentials=()) == "skipped"


def test_the_message_goes_as_html_to_the_configured_chat() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/bot123:abc/sendMessage"
        seen.update(httpx.QueryParams(request.content.decode()))
        return httpx.Response(200, json={"ok": True})

    assert notify.send_message("hello <b>world</b>", CREDS, httpx.MockTransport(handler)) == "sent"
    assert seen["chat_id"] == "42"
    assert seen["parse_mode"] == "HTML"
    assert seen["text"] == "hello <b>world</b>"


def test_a_telegram_outage_is_reported_not_raised() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"ok": False})

    assert notify.send_message("hello", CREDS, httpx.MockTransport(handler)) == "failed"


def test_a_finding_files_an_issue_and_names_it_in_the_message(monkeypatch) -> None:
    filed: list[dict] = []
    monkeypatch.setattr(notify, "file_finding", lambda *a, **k: (filed.append(k), ISSUE)[1])
    sent: list[str] = []
    monkeypatch.setattr(
        notify, "send_message", lambda text, *a, **k: (sent.append(text), "sent")[1]
    )

    outcome = notify.notify_report(_report([FINDING]), gitlab=object())

    assert outcome["issue"] == "created" and outcome["issue_iid"] == 185
    assert filed, "the finding was sent to the tracker"
    assert "#185" in sent[0]


def test_no_token_degrades_to_telegram_only(monkeypatch) -> None:
    monkeypatch.delenv("GITLAB_TOKEN", raising=False)
    seen: list[str] = []
    monkeypatch.setattr(
        notify, "send_message", lambda text, *a, **k: (seen.append(text), "sent")[1]
    )

    outcome = notify.notify_report(_report([FINDING]), credentials=CREDS)

    assert outcome["issue"] == "failed", "no token: the issue is not filed"
    assert "Issue:</b> не создан" in seen[0], "the owner is told the card is missing"


def test_notify_run_replays_an_existing_report(tmp_path, monkeypatch) -> None:
    from race import runner

    run_dir = tmp_path / "20261202T141834Z-nightly"
    run_dir.mkdir()
    (run_dir / "findings.json").write_text(json.dumps(_report([FINDING])), encoding="utf-8")
    captured: list[tuple[dict, Path]] = []
    monkeypatch.setattr(
        runner, "notify_report", lambda report, **kw: captured.append((report, kw["run_dir"]))
    )
    monkeypatch.setattr(runner, "_app_log", lambda: None)

    assert runner.main(["--notify-run", str(run_dir)]) == 0
    assert captured and captured[0][1] == run_dir
    assert captured[0][0]["run_id"] == "20261202T141834Z-nightly"
