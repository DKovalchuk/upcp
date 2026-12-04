"""Portable history tests (TASK-0345): merging must not invent or duplicate runs."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from race import history  # noqa: E402


def _run(run_id: str, started_at: str, verdict: str = "clean") -> dict:
    return {
        "run_id": run_id,
        "started_at": started_at,
        "profile": "nightly",
        "probes": [{"id": "p", "verdict": verdict}],
    }


def test_merge_orders_by_start_and_drops_duplicates() -> None:
    previous = [_run("A-nightly", "2026-12-01T00:00:00+00:00")]
    current = [
        _run("B-nightly", "2026-12-02T00:00:00+00:00"),
        _run("A-nightly", "2026-12-01T00:00:00+00:00", verdict="bug"),
    ]
    merged = history.merge_runs(previous, current)
    assert [record["run_id"] for record in merged] == ["A-nightly", "B-nightly"]
    assert merged[0]["probes"][0]["verdict"] == "bug"  # the later copy wins


def test_merge_keeps_the_window_and_drops_oldest() -> None:
    runs = [_run(f"r{i}:00-nightly", f"2026-12-{i:02d}T00:00:00+00:00") for i in range(1, 11)]
    merged = history.merge_runs(runs, [], keep=3)
    assert [record["run_id"] for record in merged] == [
        "r8:00-nightly",
        "r9:00-nightly",
        "r10:00-nightly",
    ]


def test_merge_ignores_records_without_a_run_id() -> None:
    merged = history.merge_runs([{"profile": "nightly"}], [_run("A-nightly", "2026-12-01")])
    assert [record["run_id"] for record in merged] == ["A-nightly"]


def test_artifact_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "race-history.json"
    history.write_artifact(path, [_run("A-nightly", "2026-12-01")])
    assert history.load_artifact(path) == [_run("A-nightly", "2026-12-01")]


def test_artifact_reader_accepts_jsonl_and_survives_garbage(tmp_path: Path) -> None:
    jsonl = tmp_path / "jsonl.json"
    jsonl.write_text(
        json.dumps(_run("A-nightly", "2026-12-01")) + "\n{not json\n", encoding="utf-8"
    )
    assert [record["run_id"] for record in history.load_artifact(jsonl)] == ["A-nightly"]

    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    assert history.load_artifact(empty) == []
    assert history.load_artifact(tmp_path / "absent.json") == []
