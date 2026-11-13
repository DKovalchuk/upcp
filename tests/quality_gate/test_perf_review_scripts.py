"""Tests for the perf-review agent projection/publish layer (SPEC-0035 /
TASK-0217).

RED PHASE: `scripts/perf_review.py` does not exist — import fails.

The model only writes prose; every number and every GitLab mutation goes
through this tested CLI. HTTP is mocked with `httpx.MockTransport`.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import perf_review as PR  # noqa: E402

PROJECT_ID = 10
VERDICT = {
    "schema": "upcp-perf-verdict/v1",
    "generated_at": "2026-11-13T08:00:00Z",
    "profile": "verdict",
    "verdict": "regressed",
    "reference": {"kind": "rolling_median", "samples": 3},
    "meta": {
        "commit_sha": "abc123",
        "pipeline_id": 510,
        "pipeline_url": "http://gitlab.local:8929/p/510",
    },
    "aggregate": {"p95_ms": 320.0, "p99_ms": 400.0, "rps": 45.0, "error_rate_pct": 0.0},
    "deltas": [
        {
            "scenario": "GET /api/v1/projects",
            "metric": "p95_ms",
            "reference": 200.0,
            "current": 320.0,
            "change_pct": 60.0,
            "status": "regressed",
        }
    ],
    "thresholds": {"p95_pct": 20.0},
    "history": {"available": True, "entries_used": 3},
    "gate_policy": "advisory",
}


def state_file(tmp_path: Path, **overrides) -> Path:
    state = {
        "schema": "upcp-perf-review-state/v1",
        "journal_issue_iid": 321,
        "last_pipeline_id": 0,
        "processed": [],
    }
    state.update(overrides)
    path = tmp_path / "state.json"
    path.write_text(json.dumps(state))
    return path


class FakeGitLab:
    """Records requests; responds from a per-path table."""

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
        transport = httpx.MockTransport(self.handler)
        return PR.GitLabClient("http://gitlab.local:8929", "test-token", transport=transport)


def pipeline_responses() -> dict[tuple[str, str], tuple[int, object]]:
    base = f"/api/v4/projects/{PROJECT_ID}"
    return {
        ("GET", f"{base}/pipelines"): (
            200,
            [
                {
                    "id": 510,
                    "sha": "abc123",
                    "source": "push",
                    "created_at": "2026-11-13T08:00:00Z",
                    "ref": "develop",
                },
            ],
        ),
        ("GET", f"{base}/pipelines/510/jobs"): (
            200,
            [
                {"id": 7777, "name": "perf:verdict", "status": "success"},
            ],
        ),
        ("GET", f"{base}/jobs/7777/artifacts/perf-verdict.json"): (200, VERDICT),
        ("GET", f"{base}/jobs/7777/artifacts/perf-verdict.md"): (200, "# Perf report\n"),
        ("GET", f"{base}/repository/compare"): (
            200,
            {
                "commits": [{"id": "abc123", "title": "feat: something"}],
                "diffs": [{"new_path": "backend/app/x.py", "new_file": False}],
            },
        ),
        ("GET", f"{base}/merge_requests"): (
            200,
            [
                {
                    "iid": 148,
                    "title": "feat: something",
                    "state": "merged",
                    "merge_commit_sha": "abc123",
                    "merged_at": "2026-11-13T07:50:00Z",
                },
            ],
        ),
        ("POST", f"{base}/issues/321/notes"): (201, {"id": 9001}),
        ("POST", f"{base}/merge_requests/148/notes"): (201, {"id": 9002}),
    }


def test_gate_is_silent_when_idle(tmp_path: Path, capsys):
    fake = FakeGitLab({("GET", f"/api/v4/projects/{PROJECT_ID}/pipelines"): (200, [])})
    rc = PR.main(["gate", "--state", str(state_file(tmp_path))], client=fake.client())
    captured = capsys.readouterr()
    assert rc == 0
    assert captured.out.strip() == "", "idle gate must print nothing"


def test_gate_reports_due_pipelines(tmp_path: Path, capsys):
    fake = FakeGitLab(pipeline_responses())
    rc = PR.main(["gate", "--state", str(state_file(tmp_path))], client=fake.client())
    captured = capsys.readouterr()
    assert rc == 0
    assert "due:" in captured.out


def test_prepare_writes_bounded_pack(tmp_path: Path):
    fake = FakeGitLab(pipeline_responses())
    rc = PR.main(
        ["prepare", "--state", str(state_file(tmp_path)), "--out", str(tmp_path / "out")],
        client=fake.client(),
    )
    assert rc == 0
    pack_path = tmp_path / "out" / "pipeline-510.json"
    prompt_path = tmp_path / "out" / "pipeline-510.prompt.md"
    assert pack_path.exists() and prompt_path.exists()
    pack = json.loads(pack_path.read_text())
    assert pack["schema"] == "upcp-perf-review-pack/v1"
    assert pack["pipeline_id"] == 510
    assert pack["verdict"]["verdict"] == "regressed"
    assert pack["merged_mrs"][0]["iid"] == 148
    assert pack["diffstat"]["files"] == 1
    prompt = prompt_path.read_text()
    assert "PERF-ASSESSMENT-template.md" in prompt
    assert "regressed" in prompt


def test_prepare_caps_backlog(tmp_path: Path):
    base = f"/api/v4/projects/{PROJECT_ID}"
    responses = pipeline_responses()
    responses[("GET", f"{base}/pipelines")] = (
        200,
        [
            {
                "id": 510 + i,
                "sha": f"sha{i}",
                "source": "push",
                "created_at": "2026-11-13T08:00:00Z",
                "ref": "develop",
            }
            for i in range(9)
        ],
    )
    fake = FakeGitLab(responses)
    PR.main(
        ["prepare", "--state", str(state_file(tmp_path)), "--out", str(tmp_path / "out")],
        client=fake.client(),
    )
    packs = sorted((tmp_path / "out").glob("pipeline-*.json"))
    assert 0 < len(packs) <= 5, "backlog must be capped at 5 pipelines"


def test_publish_dry_run_makes_no_writes(tmp_path: Path, capsys):
    fake = FakeGitLab(pipeline_responses())
    text = tmp_path / "assessment.md"
    text.write_text("### verdict\n\nBody with numbers from verdict.json.\n")
    rc = PR.main(
        [
            "publish",
            "--state",
            str(state_file(tmp_path)),
            "--pipeline",
            "510",
            "--text",
            str(text),
            "--dry-run",
        ],
        client=fake.client(),
    )
    assert rc == 0
    assert not [r for r in fake.requests if r[0] == "POST"], "dry-run must not POST"
    assert "510" in capsys.readouterr().out


def test_publish_posts_journal_and_mr_notes_and_marks_processed(tmp_path: Path):
    fake = FakeGitLab(pipeline_responses())
    text = tmp_path / "assessment.md"
    text.write_text("### verdict\n\nBody.\n")
    state_path = state_file(tmp_path)
    rc = PR.main(
        ["publish", "--state", str(state_path), "--pipeline", "510", "--text", str(text)],
        client=fake.client(),
    )
    assert rc == 0
    posted = [r for r in fake.requests if r[0] == "POST"]
    paths = {r[1] for r in posted}
    assert f"/api/v4/projects/{PROJECT_ID}/issues/321/notes" in paths
    assert f"/api/v4/projects/{PROJECT_ID}/merge_requests/148/notes" in paths
    state = json.loads(state_path.read_text())
    assert 510 in state["processed"]


def test_publish_dedups_already_processed_pipeline(tmp_path: Path):
    fake = FakeGitLab(pipeline_responses())
    text = tmp_path / "assessment.md"
    text.write_text("### verdict\n\nBody.\n")
    state_path = state_file(tmp_path, processed=[510])
    rc = PR.main(
        ["publish", "--state", str(state_path), "--pipeline", "510", "--text", str(text)],
        client=fake.client(),
    )
    assert rc == 0
    assert not [r for r in fake.requests if r[0] == "POST"]


def test_publish_partial_failure_keeps_pipeline_unprocessed(tmp_path: Path):
    responses = pipeline_responses()
    # MR note fails, journal note succeeds
    responses[("POST", f"/api/v4/projects/{PROJECT_ID}/merge_requests/148/notes")] = (
        500,
        {"message": "boom"},
    )
    fake = FakeGitLab(responses)
    text = tmp_path / "assessment.md"
    text.write_text("### verdict\n\nBody.\n")
    state_path = state_file(tmp_path)
    rc = PR.main(
        ["publish", "--state", str(state_path), "--pipeline", "510", "--text", str(text)],
        client=fake.client(),
    )
    assert rc != 0, "partial publish must be reported"
    state = json.loads(state_path.read_text())
    assert 510 not in state["processed"]


def test_publish_rejects_text_without_required_sections(tmp_path: Path):
    fake = FakeGitLab(pipeline_responses())
    text = tmp_path / "assessment.md"
    text.write_text("model returned prose without the template\n")
    rc = PR.main(
        ["publish", "--state", str(state_file(tmp_path)), "--pipeline", "510", "--text", str(text)],
        client=fake.client(),
    )
    assert rc == 2
    assert not [r for r in fake.requests if r[0] == "POST"]


def test_gate_wrapper_is_executable():
    script = REPO_ROOT / "scripts" / "perf_review_gate.sh"
    assert script.is_file(), "gate wrapper is missing"
    assert os.access(script, os.X_OK), "gate wrapper must be executable"
