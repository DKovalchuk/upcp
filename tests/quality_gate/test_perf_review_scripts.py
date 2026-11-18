"""Tests for the event-only perf review CLI (TASK-0305).

Quiet gate = no stdout, no model turn; event gate = one pack + one line.
Publish delivers to Telegram only and never writes to GitLab.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import perf_notify as PN  # noqa: E402
from scripts import perf_review as PR  # noqa: E402

PROJECT_ID = 10
BASE = f"/api/v4/projects/{PROJECT_ID}"


def verdict(*, status: str = "regressed", deltas: list[dict] | None = None) -> dict:
    return {
        "schema": "upcp-perf-verdict/v1",
        "profile": "verdict",
        "verdict": status,
        "reference": {"kind": "rolling_median", "samples": 3},
        "aggregate": {"p95_ms": 200.0, "p99_ms": 400.0, "rps": 20.0, "error_rate_pct": 0.0},
        "deltas": deltas
        if deltas is not None
        else [
            {
                "scenario": "GET /api/v1/projects",
                "metric": "p95_ms",
                "reference": 100.0,
                "current": 140.0,
                "change_pct": 40.0,
                "status": "regressed",
            }
        ],
        "scenarios": [{"scenario": "GET /api/v1/projects", "total_requests": 50}],
        "slo_pass_ratio": 1.0,
    }


class FakeGitLab:
    def __init__(self, payload: dict):
        self.payload = payload
        self.requests: list[tuple[str, str]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append((request.method, request.url.path))
        path = request.url.path
        if path == f"{BASE}/pipelines":
            return httpx.Response(
                200,
                json=[{"id": 700, "sha": "abc123", "created_at": "2026-11-18T10:00:00Z"}],
            )
        if path == f"{BASE}/pipelines/700/jobs":
            return httpx.Response(
                200, json=[{"id": 900, "name": "perf:verdict", "status": "success"}]
            )
        if path == f"{BASE}/jobs/900/artifacts/perf-verdict.json":
            return httpx.Response(200, json=self.payload)
        if path == f"{BASE}/repository/compare":
            return httpx.Response(
                200, json={"diffs": [{"new_path": "backend/app/x.py"}], "commits": [{}]}
            )
        if path == f"{BASE}/merge_requests":
            return httpx.Response(200, json=[{"iid": 160, "title": "feat: x"}])
        return httpx.Response(404, json={"message": "404"})

    def client(self) -> PR.GitLabClient:
        return PR.GitLabClient(
            "http://gitlab.local:8929", "test-token", transport=httpx.MockTransport(self.handler)
        )


class FakeTelegram:
    def __init__(self, status: int = 200):
        self.status = status
        self.requests: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(
            {
                "url": str(request.url),
                "body": request.content.decode("utf-8", errors="replace"),
            }
        )
        return httpx.Response(self.status, json={"ok": self.status < 400})

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


def state_file(tmp_path: Path) -> Path:
    path = tmp_path / "state.json"
    path.write_text(
        json.dumps(
            {
                "schema": "upcp-perf-review-state/v1",
                "last_pipeline_id": 0,
                "last_commit_sha": "",
                "processed": [],
                "events": {},
                "slo_streak": {},
            }
        )
    )
    return path


def run_gate(state_path: Path, pack_dir: Path, fake: FakeGitLab) -> int:
    return PR.main(
        ["gate", "--state", str(state_path), "--pack-dir", str(pack_dir)],
        client=fake.client(),
    )


def telegram_env(monkeypatch, fake: FakeTelegram) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "TEST")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(PN, "TELEGRAM_TRANSPORT", fake.transport())


def publish(state_path: Path, pack: Path, text: Path) -> int:
    return PR.main(
        [
            "publish",
            "--state",
            str(state_path),
            "--pipeline",
            "700",
            "--text",
            str(text),
            "--pack",
            str(pack),
        ],
        client=PR.GitLabClient("http://gitlab.local:8929", "test-token"),
    )


REPORT = "### Perf assessment — verdict · pipeline #700\n\np95 вырос на 40.0 % до 140.0 мс.\n"


def test_quiet_gate_is_silent_and_advances_the_cursor(tmp_path: Path, capsys):
    fake = FakeGitLab(verdict(status="neutral", deltas=[]))
    state_path = state_file(tmp_path)
    pack_dir = tmp_path / "packs"

    assert run_gate(state_path, pack_dir, fake) == 0

    assert capsys.readouterr().out.strip() == "", "quiet gate must print nothing"
    state = json.loads(state_path.read_text())
    assert state["last_pipeline_id"] == 700
    assert state["processed"] == [700]
    assert list(pack_dir.glob("event-*.json")) == []


def test_event_gate_emits_one_pack_and_keeps_the_cursor(tmp_path: Path, capsys):
    fake = FakeGitLab(verdict())
    state_path = state_file(tmp_path)
    pack_dir = tmp_path / "packs"

    assert run_gate(state_path, pack_dir, fake) == 0

    out = capsys.readouterr().out.strip()
    assert out.startswith("event: pipeline=700")
    pack_file = pack_dir / "event-700.json"
    assert pack_file.is_file()
    assert (pack_dir / "event-700.prompt.md").is_file()
    pack = json.loads(pack_file.read_text())
    assert pack["events"][0]["detector"] == "sharp_drop"
    state = json.loads(state_path.read_text())
    assert state["last_pipeline_id"] == 0, "cursor waits for delivery"
    assert state["pending_pipeline_id"] == 700


def test_publish_sends_telegram_only(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(verdict())
    state_path = state_file(tmp_path)
    pack_dir = tmp_path / "packs"
    run_gate(state_path, pack_dir, fake)
    text = tmp_path / "report.md"
    text.write_text(REPORT)
    tg = FakeTelegram()
    telegram_env(monkeypatch, tg)

    fake_requests_before = len(fake.requests)
    assert publish(state_path, pack_dir / "event-700.json", text) == 0

    assert len(tg.requests) == 1
    assert "/botTEST/sendDocument" in tg.requests[0]["url"]
    assert "pipeline #700" in tg.requests[0]["body"]
    assert len(fake.requests) == fake_requests_before, "publish must not touch GitLab"
    assert (pack_dir / "event-700.report.md").read_text() == REPORT
    state = json.loads(state_path.read_text())
    assert 700 in state["processed"]
    assert state["last_pipeline_id"] == 700
    assert state["events"]


def test_publish_without_credentials_fails_and_keeps_the_event(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(verdict())
    state_path = state_file(tmp_path)
    pack_dir = tmp_path / "packs"
    run_gate(state_path, pack_dir, fake)
    text = tmp_path / "report.md"
    text.write_text(REPORT)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(PN, "CREDENTIALS_FILE", tmp_path / "absent.env")

    assert publish(state_path, pack_dir / "event-700.json", text) == 2
    state = json.loads(state_path.read_text())
    assert state["processed"] == []
    assert not (pack_dir / "event-700.report.md").exists()


def test_publish_rejects_numbers_not_in_the_pack(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(verdict())
    state_path = state_file(tmp_path)
    pack_dir = tmp_path / "packs"
    run_gate(state_path, pack_dir, fake)
    text = tmp_path / "report.md"
    text.write_text("### Perf assessment — verdict · pipeline #700\n\np95 вырос на 900.0 %.\n")
    telegram_env(monkeypatch, FakeTelegram())

    assert publish(state_path, pack_dir / "event-700.json", text) == 2


def test_publish_rejects_a_report_without_heading(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(verdict())
    state_path = state_file(tmp_path)
    pack_dir = tmp_path / "packs"
    run_gate(state_path, pack_dir, fake)
    text = tmp_path / "report.md"
    text.write_text("просто проза\n")
    telegram_env(monkeypatch, FakeTelegram())

    assert publish(state_path, pack_dir / "event-700.json", text) == 2


def test_publish_dry_run_writes_nothing(tmp_path: Path, monkeypatch):
    fake = FakeGitLab(verdict())
    state_path = state_file(tmp_path)
    pack_dir = tmp_path / "packs"
    run_gate(state_path, pack_dir, fake)
    text = tmp_path / "report.md"
    text.write_text(REPORT)
    tg = FakeTelegram()
    telegram_env(monkeypatch, tg)

    rc = PR.main(
        [
            "publish",
            "--state",
            str(state_path),
            "--pipeline",
            "700",
            "--text",
            str(text),
            "--pack",
            str(pack_dir / "event-700.json"),
            "--dry-run",
        ],
        client=PR.GitLabClient("http://gitlab.local:8929", "test-token"),
    )

    assert rc == 0
    assert tg.requests == []
    assert not (pack_dir / "event-700.report.md").exists()


def test_pending_event_is_reprinted_without_re_evaluation(tmp_path: Path, capsys):
    fake = FakeGitLab(verdict())
    state_path = state_file(tmp_path)
    pack_dir = tmp_path / "packs"
    run_gate(state_path, pack_dir, fake)
    first = capsys.readouterr().out.strip()
    state_before = state_path.read_text()

    assert run_gate(state_path, pack_dir, fake) == 0

    assert capsys.readouterr().out.strip() == first
    assert state_path.read_text() == state_before, "retry must not move the state"
