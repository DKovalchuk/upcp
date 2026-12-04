"""Contract-detector tests (TASK-0345): the map must be boring and exact."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from race import coverage  # noqa: E402


def _spec() -> dict:
    return {
        "paths": {
            "/api/v1/tasks/{task_id}": {"patch": {}, "get": {}},
            "/api/v1/tasks/{task_id}/claims": {"post": {}},
            "/api/v1/projects": {"post": {}, "get": {}},
            "/api/v1/projects/{project_id}/features": {"post": {}},
        }
    }


def test_normalize_path_drops_parameter_names() -> None:
    assert coverage.normalize_path("/api/v1/tasks/{task_id}/") == "/api/v1/tasks/{}"
    assert coverage.normalize_path("/x/{a}/{b}") == "/x/{}/{}"
    assert coverage.normalize_path("") == "/"


def test_area_is_the_segment_after_the_version() -> None:
    assert coverage.area_of("/api/v1/tasks/{id}") == "tasks"
    assert coverage.area_of("/api/v1/notification-channels") == "notification-channels"
    assert coverage.area_of("/health") == "health"


def test_write_endpoints_ignore_reads_and_are_sorted() -> None:
    found = coverage.write_endpoints(_spec())
    assert found == [
        ("PATCH", "/api/v1/tasks/{}"),
        ("POST", "/api/v1/projects"),
        ("POST", "/api/v1/projects/{}/features"),
        ("POST", "/api/v1/tasks/{}/claims"),
    ]


def test_gaps_name_uncovered_operations_and_groups_them() -> None:
    hypotheses = [
        {
            "id": "delivery-t4-project-slug",
            "class": "T4",
            "method": "POST",
            "endpoint": "/api/v1/projects",
            "source": "delivery.yaml",
        }
    ]
    report = coverage.gaps(_spec(), hypotheses)
    assert report["write_operations"] == 4
    assert report["covered"] == 1
    assert {"method": "PATCH", "path": "/api/v1/tasks/{}", "area": "tasks"} in report["uncovered"]
    assert report["uncovered_by_area"]["projects"] == 1  # the features create
    assert report["stale_hypotheses"] == []


def test_gaps_flag_hypotheses_pointing_at_vanished_operations() -> None:
    hypotheses = [
        {
            "id": "old-probe",
            "class": "T1",
            "method": "POST",
            "endpoint": "/api/v1/legacy",
            "source": "old.yaml",
        }
    ]
    report = coverage.gaps(_spec(), hypotheses)
    assert report["stale_hypotheses"][0]["id"] == "old-probe"


def test_a_fully_covered_contract_reports_no_gaps() -> None:
    hypotheses = [
        {"id": f"h{i}", "class": "T4", "method": m, "endpoint": p, "source": "x.yaml"}
        for i, (m, p) in enumerate(coverage.write_endpoints(_spec()))
    ]
    report = coverage.gaps(_spec(), hypotheses)
    assert report["uncovered"] == []
    assert report["covered"] == report["write_operations"]


def test_load_hypotheses_reads_yaml_and_skips_unknown_shapes(tmp_path: Path) -> None:
    (tmp_path / "ok.yaml").write_text(
        "hypotheses:\n"
        "  - id: a\n    class: T1\n    method: post\n    endpoint: /api/v1/x/{id}\n"
        "  - id: broken\n"
        "  - id: b\n    class: T4\n    method: PATCH\n    endpoint: /api/v1/y\n",
        encoding="utf-8",
    )
    (tmp_path / "garbage.yaml").write_text("- not a mapping\n", encoding="utf-8")
    rows = coverage.load_hypotheses(tmp_path)
    assert [row["id"] for row in rows] == ["a", "b"]
    assert rows[0]["method"] == "POST"
    assert rows[0]["endpoint"] == "/api/v1/x/{}"


def test_cli_writes_the_report_and_never_fails_on_gaps(tmp_path: Path) -> None:
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(_spec()), encoding="utf-8")
    hypotheses = tmp_path / "hypotheses"
    hypotheses.mkdir()
    (hypotheses / "delivery.yaml").write_text(
        "hypotheses:\n  - id: p\n    method: POST\n    endpoint: /api/v1/projects\n",
        encoding="utf-8",
    )
    out = tmp_path / "coverage.json"
    rc = coverage.main(
        ["--spec", str(spec), "--hypotheses", str(hypotheses), "--json", str(out)]
    )
    assert rc == 0
    assert json.loads(out.read_text(encoding="utf-8"))["covered"] == 1


def test_fail_on_gaps_is_opt_in(tmp_path: Path) -> None:
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(_spec()), encoding="utf-8")
    hypotheses = tmp_path / "hypotheses"
    hypotheses.mkdir()
    args = ["--spec", str(spec), "--hypotheses", str(hypotheses)]
    assert coverage.main(args) == 0
    assert coverage.main([*args, "--fail-on-gaps"]) == 1
