"""Durable run history of the contour (TASK-0341, SPEC-0036 §9).

`findings.json` dies with the run directory (30 days, TASK-0340). Without a
small append-only file a flake is indistinguishable from a first-time
finding, and a trend across nights does not exist at all. The history is a
plain JSONL: one line per run, cheap to append, safe to lose a line of.

The reader must survive a damaged file — a truncated line is a fact of life
when a job is killed mid-write, and it may not turn a diagnosis into a crash.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race import history  # noqa: E402


def _finding(probe: str, verdict: str = "clean", klass: str = "T1") -> dict:
    return {
        "class": klass,
        "probe": probe,
        "verdict": verdict,
        "reproducibility": "0/5",
    }


def _record(run_id: str, probes: list[dict], **over) -> dict:
    return history.run_record(
        run_id=run_id,
        profile=over.get("profile", "smoke"),
        started_at=over.get("started_at", ""),
        duration_s=over.get("duration_s", 12.5),
        outcome=over.get("outcome", "ran"),
        skipped=over.get("skipped", []),
        findings=probes,
    )


def test_append_writes_one_json_line_per_run(tmp_path: Path) -> None:
    path = tmp_path / "history.jsonl"
    history.append_run(_record("r1", [_finding("p1")]), path)
    history.append_run(_record("r2", [_finding("p1")]), path)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["run_id"] == "r1"
    assert json.loads(lines[1])["run_id"] == "r2"
    assert path.read_text(encoding="utf-8").endswith("\n")


def test_append_creates_the_parent_directory(tmp_path: Path) -> None:
    path = tmp_path / "results" / "history.jsonl"
    history.append_run(_record("r1", [_finding("p1")]), path)
    assert path.is_file()


def test_the_record_keeps_the_contract_fields() -> None:
    record = _record(
        "20261204T161530Z-smoke",
        [_finding("delivery-t1-project-persisted", "bug", "T1")],
        outcome="ran",
        skipped=["delivery-t4-project-slug"],
    )

    assert record["run_id"] == "20261204T161530Z-smoke"
    assert record["profile"] == "smoke"
    assert record["started_at"] == "2026-12-04T16:15:30+00:00"
    assert record["duration_s"] == 12.5
    assert record["outcome"] == "ran"
    assert record["skipped"] == ["delivery-t4-project-slug"]
    assert record["probes"] == [
        {
            "id": "delivery-t1-project-persisted",
            "class": "T1",
            "verdict": "bug",
            "reproducibility": "0/5",
        }
    ]


def test_an_explicit_started_at_is_kept_as_given() -> None:
    record = _record("r1", [], started_at="2026-12-04T10:00:00+00:00")
    assert record["started_at"] == "2026-12-04T10:00:00+00:00"


def test_a_missing_file_reads_as_empty(tmp_path: Path) -> None:
    assert history.read_runs(tmp_path / "absent.jsonl") == []


def test_an_empty_file_reads_as_empty(tmp_path: Path) -> None:
    path = tmp_path / "history.jsonl"
    path.write_text("", encoding="utf-8")
    assert history.read_runs(path) == []


def test_damaged_lines_are_skipped_not_raised(tmp_path: Path) -> None:
    path = tmp_path / "history.jsonl"
    good_a = json.dumps(_record("r1", [_finding("p1")]))
    good_b = json.dumps(_record("r2", [_finding("p1")]))
    path.write_text(
        "\n".join([good_a, '{"run_id": "broken"', "not json at all", "[1, 2, 3]", good_b]) + "\n",
        encoding="utf-8",
    )

    runs = history.read_runs(path)

    assert [r["run_id"] for r in runs] == ["r1", "r2"], "a damaged line may not hide its neighbours"


def test_an_unreadable_file_does_not_raise(tmp_path: Path) -> None:
    path = tmp_path / "history.jsonl"
    path.write_bytes(b"\xff\xfe\x00 garbage")
    assert history.read_runs(path) == []


def test_read_runs_keeps_the_last_window_in_order(tmp_path: Path) -> None:
    path = tmp_path / "history.jsonl"
    for index in range(25):
        history.append_run(_record(f"r{index}", [_finding("p1")]), path)

    runs = history.read_runs(path, limit=20)

    assert [r["run_id"] for r in runs] == [f"r{index}" for index in range(5, 25)]
    assert len(runs) == 20


def test_probe_history_counts_runs_and_lists_verdicts_in_order(tmp_path: Path) -> None:
    path = tmp_path / "history.jsonl"
    history.append_run(_record("r1", [_finding("p1", "clean")]), path)
    history.append_run(_record("r2", [_finding("p1", "flake")]), path)
    history.append_run(_record("r3", [_finding("p1", "bug")]), path)

    block = history.probe_history(["p1"], path=path)

    assert block == {"p1": {"runs": 3, "last_verdicts": ["clean", "flake", "bug"]}}


def test_probe_history_window_is_the_last_n_runs(tmp_path: Path) -> None:
    path = tmp_path / "history.jsonl"
    verdicts = ["clean"] * 24 + ["bug"]
    for index, verdict in enumerate(verdicts):
        history.append_run(_record(f"r{index}", [_finding("p1", verdict)]), path)

    block = history.probe_history(["p1"], path=path, runs=20)

    assert block["p1"]["runs"] == 20
    assert block["p1"]["last_verdicts"] == ["clean"] * 19 + ["bug"]


def test_probe_history_ignores_runs_where_the_probe_was_skipped(tmp_path: Path) -> None:
    path = tmp_path / "history.jsonl"
    history.append_run(_record("r1", [_finding("p1")], outcome="budget_exhausted"), path)
    history.append_run(_record("r2", [_finding("p2")]), path)

    block = history.probe_history(["p1", "p2"], path=path)

    assert block["p1"]["runs"] == 1
    assert block["p2"]["runs"] == 1
    assert "p3" not in history.probe_history(["p3"], path=path), "an unseen probe has no history"


def test_probe_history_survives_a_malformed_probe_list(tmp_path: Path) -> None:
    path = tmp_path / "history.jsonl"
    path.write_text(
        "\n".join(
            [
                json.dumps({"run_id": "r1", "probes": "not a list"}),
                json.dumps({"run_id": "r2", "probes": [{"id": "p1", "verdict": "clean"}]}),
                json.dumps({"run_id": "r3", "probes": [{"no_id": True}, "junk"]}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    assert history.probe_history(["p1"], path=path) == {
        "p1": {"runs": 1, "last_verdicts": ["clean"]}
    }


def test_started_at_is_iso_utc_from_the_run_id() -> None:
    assert history.iso_started_at("20261204T161530Z-nightly") == "2026-12-04T16:15:30+00:00"
    assert history.iso_started_at("not-a-run-id") == ""
