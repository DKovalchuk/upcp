"""Contract of the GitLab issue a finding produces (TASK-0295).

The owner hands the issue number to an agent, so the issue must be
self-sufficient: what broke, expected vs observed, the exact repro command,
the evidence, the app-log tail, the build, and the artifacts as uploads.
One open issue per fingerprint — a nightly finding must not become a stream
of duplicates.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race import gitlab  # noqa: E402

PROJECT = "10"
ISSUE_URL = "http://gitlab.local:8929/dmitry.kovalchuk/upcp/-/issues/185"


def _finding(repro: Path) -> dict:
    return {
        "fingerprint": "abe986cd95d3912a",
        "class": "T6",
        "area": "delivery",
        "endpoint": "/api/v1/tasks/{task_id}/claim",
        "oracle": "O5",
        "reproducibility": "4/5",
        "verdict": "probabilistic bug",
        "severity": "high",
        "detail": "O5: 4 server error(s) instead of a conflict ([500])",
        "repro_path": str(repro),
        "suspected_layer": "unknown",
        "provocation": "N agents claim the same ready task behind an asyncio barrier",
        "expected": "exactly one 2xx claim and the rest 409 (never a 500)",
        "probe": "delivery-t6-task-claim",
    }


def _report() -> dict:
    return {
        "run_id": "20261202T141834Z-nightly",
        "profile": "nightly",
        "outcome": "ran",
        "base_url": "http://localhost:38084",
        "context": {
            "branch": "develop",
            "commit": "342ff4e1c0ffee1234",
            "pipeline_id": "753",
            "job_url": "http://gitlab.local:8929/job/1",
        },
        "findings": [],
    }


class Recorder:
    def __init__(self, *, existing: list[dict] | None = None) -> None:
        self.existing = existing or []
        self.calls: list[tuple[str, str, dict]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        payload = {}
        if request.content:
            try:
                payload = json.loads(request.content)
            except json.JSONDecodeError:
                payload = {"raw": request.content.decode(errors="replace")}
        self.calls.append((request.method, request.url.path, payload))
        if request.method == "GET" and request.url.path.endswith("/issues"):
            return httpx.Response(200, json=self.existing)
        if request.url.path.endswith("/uploads"):
            return httpx.Response(201, json={"markdown": "[file](/uploads/abc/file)"})
        if request.method == "POST" and request.url.path.endswith("/issues"):
            return httpx.Response(201, json={"iid": 185, "web_url": ISSUE_URL})
        if request.method == "POST" and request.url.path.endswith("/notes"):
            return httpx.Response(201, json={"id": 1})
        return httpx.Response(404, json={"message": "not found"})

    def client(self) -> gitlab.GitLab:
        return gitlab.GitLab(
            "http://gitlab.local:8929",
            "token",
            PROJECT,
            transport=httpx.MockTransport(self.handler),
        )

    def posts(self, suffix: str) -> list[dict]:
        return [p for m, path, p in self.calls if m == "POST" and path.endswith(suffix)]


def _repro(tmp_path: Path) -> Path:
    path = tmp_path / "delivery-t6-repro.sh"
    path.write_text(
        "#!/usr/bin/env bash\n"
        "# T6 (claim)\n"
        "RACE_SEED=1234 RACE_WORKERS=8 \\\n"
        "  python tests/race/runner.py --profile nightly --area delivery "
        "--only delivery-t6-task-claim --report\n",
        encoding="utf-8",
    )
    return path


def test_issue_carries_everything_a_fix_needs(tmp_path: Path) -> None:
    recorder = Recorder()
    finding = _finding(_repro(tmp_path))
    app_log = tmp_path / "app.log"
    app_log.write_text("Unhandled exception [request_id=46b6] ForeignKeyViolation\n")

    ref = gitlab.file_finding(recorder.client(), _report(), finding, app_log=app_log, run_dir=None)

    assert ref.created and ref.iid == 185
    payload = recorder.posts("/issues")[0]
    body = payload["description"]
    assert "race-fingerprint:abe986cd95d3912a" in body
    assert "Одну задачу забрали сразу несколько агентов" in body
    assert "Как воспроизвести" in body
    assert "--only delivery-t6-task-claim" in body
    assert "Ожидали" in body and "exactly one 2xx claim" in body
    assert "Увидели" in body and "4 server error(s)" in body
    assert "develop" in body and "342ff4e1" in body and "пайплайн #753" in body
    assert "46b6" in body, "the app-log tail is what names a 500"
    assert "- [ ] воспроизвести" in body, "the issue is a work card, not a note"
    assert "race-finding" in str(payload["labels"])
    assert payload["assignee_ids"] == [4]


def test_artifacts_are_uploaded_and_linked(tmp_path: Path) -> None:
    recorder = Recorder()
    repro = _repro(tmp_path)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "findings.json").write_text("{}", encoding="utf-8")

    gitlab.file_finding(recorder.client(), _report(), _finding(repro), run_dir=run_dir)

    uploads = recorder.posts("/uploads")
    assert len(uploads) == 2, "repro.sh and findings.json travel with the issue"
    body = recorder.posts("/issues")[0]["description"]
    assert "/uploads/abc/file" in body


def test_a_repeat_adds_a_note_instead_of_a_second_issue(tmp_path: Path) -> None:
    existing = [
        {
            "iid": 42,
            "web_url": "http://gitlab.local:8929/-/issues/42",
            "description": f"<!-- race-fingerprint:{_finding(_repro(tmp_path))['fingerprint']} -->",
        }
    ]
    recorder = Recorder(existing=existing)

    ref = gitlab.file_finding(recorder.client(), _report(), _finding(_repro(tmp_path)))

    assert ref.iid == 42 and not ref.created
    assert not recorder.posts("/issues"), "one open issue per fingerprint"
    note = recorder.posts("/notes")[0]["body"]
    assert "Снова воспроизвелось" in note
    assert "20261202T141834Z-nightly" in note and "342ff4e1" in note


def test_no_token_means_no_client(monkeypatch) -> None:
    monkeypatch.delenv("GITLAB_TOKEN", raising=False)
    assert gitlab.from_env() is None
