"""Tests for perf alerting: report file, GitLab issue, Telegram digest.

RED PHASE: `scripts/perf_notify.py` does not exist yet (TASK-0226).

The model writes prose; every number, every alert decision and every outbound
mutation lives in the tested CLI. GitLab is mocked with `httpx.MockTransport`,
Telegram with a recording mock transport.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import perf_notify as PN  # noqa: E402
from scripts import perf_review as PR  # noqa: E402

PROJECT_ID = 10
BASE = f"/api/v4/projects/{PROJECT_ID}"
KEY = "GET /api/v1/projects|p95_ms"
REG_DELTA = {
    "scenario": "GET /api/v1/projects",
    "metric": "p95_ms",
    "reference": 200.0,
    "current": 320.0,
    "change_pct": 60.0,
    "status": "regressed",
}
REPORT = "### Perf assessment — verdict · pipeline #510\n\np95 вырос, шутка про грелку.\n"


def make_pack(
    pipeline_id: int = 510,
    verdict: str = "regressed",
    profile: str = "verdict",
    deltas: list[dict] | None = None,
) -> dict:
    return {
        "schema": "upcp-perf-review-pack/v1",
        "pipeline_id": pipeline_id,
        "commit_sha": "abc123",
        "pipeline_url": f"http://gitlab.local:8929/p/{pipeline_id}",
        "profile": profile,
        "verdict": {
            "schema": "upcp-perf-verdict/v1",
            "profile": profile,
            "verdict": verdict,
            "reference": {"kind": "rolling_median", "samples": 3},
            "deltas": [REG_DELTA] if deltas is None else deltas,
        },
        "report_excerpt": "",
        "merged_mrs": [],
        "diffstat": {"files": 1, "commits": 1},
    }


class FakeGitLab:
    def __init__(self, responses: dict[tuple[str, str], tuple[int, object]] | None = None):
        self.responses = responses or {}
        self.requests: list[tuple[str, str, dict | None]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        payload = None
        if request.content:
            try:
                payload = json.loads(request.content)
            except json.JSONDecodeError:
                payload = None
        self.requests.append((request.method, request.url.path, payload))
        key = (request.method, request.url.path)
        if key not in self.responses:
            return httpx.Response(404, json={"message": "404 Not Found"})
        status, body = self.responses[key]
        if isinstance(body, (dict, list)):
            return httpx.Response(status, json=body)
        return httpx.Response(status, text=str(body))

    def client(self) -> PR.GitLabClient:
        return PR.GitLabClient(
            "http://gitlab.local:8929",
            "test-token",
            transport=httpx.MockTransport(self.handler),
        )


class FakeTelegram:
    def __init__(self, status: int = 200):
        self.status = status
        self.requests: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(
            {
                "url": str(request.url),
                "content_type": request.headers.get("content-type", ""),
                "body": request.content.decode("utf-8", errors="replace"),
            }
        )
        return httpx.Response(self.status, json={"ok": self.status < 400})

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


def gitlab_responses() -> dict[tuple[str, str], tuple[int, object]]:
    return {
        ("GET", f"{BASE}/pipelines/510"): (
            200,
            {"id": 510, "sha": "abc123", "status": "success"},
        ),
        ("GET", f"{BASE}/merge_requests"): (
            200,
            [{"iid": 148, "merge_commit_sha": "abc123", "title": "feat: x"}],
        ),
        ("POST", f"{BASE}/issues/321/notes"): (201, {"id": 1}),
        ("POST", f"{BASE}/merge_requests/148/notes"): (201, {"id": 2}),
        ("POST", f"{BASE}/issues"): (201, {"iid": 55}),
    }


def setup(tmp_path: Path, pack: dict | None, **state_overrides) -> tuple[Path, Path]:
    state_dir = tmp_path / "perf-review"
    state_dir.mkdir(parents=True, exist_ok=True)
    if pack is not None:
        (state_dir / f"pipeline-{pack['pipeline_id']}.json").write_text(json.dumps(pack))
    state = {
        "schema": "upcp-perf-review-state/v1",
        "journal_issue_iid": 321,
        "last_pipeline_id": 0,
        "processed": [],
    }
    state.update(state_overrides)
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state))
    text_path = tmp_path / "report.md"
    text_path.write_text(REPORT)
    return state_path, text_path


def publish(state_path: Path, text_path: Path, fake: FakeGitLab) -> int:
    return PR.main(
        ["publish", "--state", str(state_path), "--pipeline", "510", "--text", str(text_path)],
        client=fake.client(),
    )


def telegram_env(monkeypatch, fake: FakeTelegram) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "TEST")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(PN, "TELEGRAM_TRANSPORT", fake.transport())


def posts(fake: FakeGitLab, path: str) -> list[dict]:
    return [p for (m, url, p) in fake.requests if m == "POST" and url == path]


def test_regression_keys_use_scenario_and_metric():
    verdict = {"deltas": [REG_DELTA, dict(REG_DELTA, metric="rps", status="improved")]}
    assert PN.regression_keys(verdict) == [KEY]


def test_alert_on_regressed_verdict_without_history():
    alert = PN.evaluate(make_pack(), {})
    assert alert is not None
    assert alert["reasons"] == ["verdict_regressed"]
    assert alert["all_keys"] == [KEY]
    assert alert["new_keys"] == [], "no previous run means nothing is 'new'"


def test_no_alert_for_neutral_verdict_and_repeated_regressions():
    neutral = make_pack(verdict="neutral", deltas=[])
    assert PN.evaluate(neutral, {"regression_keys": [KEY], "regression_profile": "verdict"}) is None

    repeated = make_pack(verdict="neutral")
    state = {"regression_keys": [KEY], "regression_profile": "verdict"}
    assert PN.evaluate(repeated, state) is None


def test_new_regression_relative_to_previous_run():
    other = dict(REG_DELTA, scenario="POST /api/v1/projects", metric="rps")
    alert = PN.evaluate(
        make_pack(verdict="neutral", deltas=[REG_DELTA, other]),
        {"regression_keys": [KEY], "regression_profile": "verdict"},
    )
    assert alert is not None
    assert alert["reasons"] == ["new_regression"]
    assert alert["new_keys"] == ["POST /api/v1/projects|rps"]


def test_profile_change_makes_every_regression_new():
    alert = PN.evaluate(make_pack(), {"regression_keys": [KEY], "regression_profile": "load"})
    assert alert is not None
    assert "new_regression" in alert["reasons"]
    assert alert["new_keys"] == [KEY]


def test_caption_is_bounded():
    caption = PN.build_caption(
        510, {"verdict": "regressed"}, {"new_keys": ["x" * 2000], "all_keys": []}
    )
    assert len(caption) <= 1024


def test_publish_delivers_issue_and_telegram(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(gitlab_responses())
    tg = FakeTelegram()
    telegram_env(monkeypatch, tg)
    state_path, text_path = setup(tmp_path, make_pack())

    assert publish(state_path, text_path, fake) == 0

    issues = posts(fake, f"{BASE}/issues")
    assert len(issues) == 1
    assert "510" in issues[0]["title"]
    assert issues[0]["labels"] == "perf,perf-alert"
    assert issues[0]["assignee_ids"] == [4]
    assert "@dmitry.kovalchuk" in issues[0]["description"]

    assert len(tg.requests) == 1
    message = tg.requests[0]
    assert "/botTEST/sendDocument" in message["url"]
    assert "multipart/form-data" in message["content_type"]
    assert 'name="chat_id"' in message["body"]
    assert "pipeline #510" in message["body"]

    report = tmp_path / "perf-review" / "pipeline-510.report.md"
    assert report.read_text() == REPORT

    state = json.loads(state_path.read_text())
    assert state["regression_keys"] == [KEY]
    assert state["regression_profile"] == "verdict"
    assert state["alerts"]["510"]["telegram"] == "sent"


def test_publish_without_alert_sends_no_notification(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(gitlab_responses())
    tg = FakeTelegram()
    telegram_env(monkeypatch, tg)
    state_path, text_path = setup(tmp_path, make_pack(verdict="neutral", deltas=[]))

    assert publish(state_path, text_path, fake) == 0

    assert posts(fake, f"{BASE}/issues") == []
    assert tg.requests == []
    assert len(posts(fake, f"{BASE}/issues/321/notes")) == 1
    assert len(posts(fake, f"{BASE}/merge_requests/148/notes")) == 1


def test_missing_telegram_credentials_skip_only_telegram(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(gitlab_responses())
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(PN, "CREDENTIALS_FILE", tmp_path / "absent.env")
    state_path, text_path = setup(tmp_path, make_pack())

    assert publish(state_path, text_path, fake) == 0

    assert len(posts(fake, f"{BASE}/issues")) == 1
    state = json.loads(state_path.read_text())
    assert state["alerts"]["510"]["telegram"] == "skipped"
    assert 510 in state["processed"]


def test_telegram_failure_does_not_block_publish(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(gitlab_responses())
    telegram_env(monkeypatch, FakeTelegram(status=500))
    state_path, text_path = setup(tmp_path, make_pack())

    assert publish(state_path, text_path, fake) == 0

    state = json.loads(state_path.read_text())
    assert state["alerts"]["510"]["telegram"] == "failed"
    assert 510 in state["processed"]
    assert len(posts(fake, f"{BASE}/issues/321/notes")) == 1


def test_rerun_does_not_duplicate_notifications(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(gitlab_responses())
    tg = FakeTelegram()
    telegram_env(monkeypatch, tg)
    state_path, text_path = setup(tmp_path, make_pack())

    assert publish(state_path, text_path, fake) == 0
    assert publish(state_path, text_path, fake) == 0

    assert len(posts(fake, f"{BASE}/issues")) == 1
    assert len(tg.requests) == 1


def test_free_form_assessment_is_accepted(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(gitlab_responses())
    telegram_env(monkeypatch, FakeTelegram())
    state_path, _ = setup(tmp_path, make_pack(verdict="neutral", deltas=[]))
    free_form = tmp_path / "free.md"
    free_form.write_text(
        "### Perf assessment — verdict · pipeline #510\n\n"
        "Цифры не врут: p95 как погода в ноябре. Гипотеза: кеш.\n"
    )

    rc = PR.main(
        ["publish", "--state", str(state_path), "--pipeline", "510", "--text", str(free_form)],
        client=fake.client(),
    )

    assert rc == 0
    assert len(posts(fake, f"{BASE}/issues/321/notes")) == 1


def test_no_heading_still_rejected(tmp_path: Path):
    fake = FakeGitLab(gitlab_responses())
    state_path, _ = setup(tmp_path, make_pack())
    bare = tmp_path / "bare.md"
    bare.write_text("просто проза без заголовка\n")

    rc = PR.main(
        ["publish", "--state", str(state_path), "--pipeline", "510", "--text", str(bare)],
        client=fake.client(),
    )

    assert rc == 2
    assert posts(fake, f"{BASE}/issues/321/notes") == []


@pytest.mark.parametrize("status,expected", [("regressed", "sent"), ("neutral", "skipped")])
def test_state_records_alert_only_when_triggered(tmp_path: Path, monkeypatch, status, expected):
    fake = FakeGitLab(gitlab_responses())
    telegram_env(monkeypatch, FakeTelegram())
    deltas = [REG_DELTA] if status == "regressed" else []
    state_path, text_path = setup(tmp_path, make_pack(verdict=status, deltas=deltas))

    assert publish(state_path, text_path, fake) == 0

    state = json.loads(state_path.read_text())
    if status == "regressed":
        assert state["alerts"]["510"]["telegram"] == expected
    else:
        assert "alerts" not in state or "510" not in state.get("alerts", {})
