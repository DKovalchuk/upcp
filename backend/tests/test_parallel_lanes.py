"""Lane registry contracts — the parallel-work mechanism (TASK-0300).

A "lane" is an independent stream of work: owned paths, a reserved task-id
range, its own stand, its own journal. The registry is the single source of
truth; `scripts/lane.py` enforces it in CI. These tests pin the mechanism
itself, so it cannot rot into a document nobody follows.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.lane import (  # noqa: E402
    LaneError,
    classify,
    lane_for_branch,
    load_registry,
    parse_task_id,
    resolve_lane,
    which_owns,
)

REGISTRY = """\
version: 1
shared:
  - PROJECT_STATUS.md
  - AGENTS.md
neutral:
  - tasks/**
  - docs/drafts/**
lanes:
  race:
    title: race hunting
    reserved: [219, 239]
    exclude: [225, 226]
    extra_tasks: [227]
    paths:
      - tests/race/**
      - specs/SPEC-0036*
    stand: upcp-race:3074
    journal: docs/ops/journal/race.md
  perf:
    title: performance mechanism
    reserved: [240, 289]
    extra_tasks: [225, 226]
    paths:
      - tests/performance/**
      - scripts/perf*
    stand: upcp-perf:3075
    journal: docs/ops/journal/perf.md
"""


def _registry(tmp_path: Path, text: str = REGISTRY):  # noqa: ANN202
    path = tmp_path / "lanes.yaml"
    path.write_text(text, encoding="utf-8")
    return load_registry(path)


def test_registry_exposes_lanes_ranges_and_stands(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    assert set(registry.lanes) == {"race", "perf"}
    assert registry.lanes["race"].reserved == (219, 239)
    assert registry.lanes["race"].stand == "upcp-race:3074"
    assert "PROJECT_STATUS.md" in registry.shared


def test_overlapping_ranges_are_rejected(tmp_path: Path) -> None:
    bad = REGISTRY.replace("reserved: [240, 289]", "reserved: [230, 289]")
    with pytest.raises(LaneError, match="overlap"):
        _registry(tmp_path, bad)


def test_a_task_lands_in_exactly_one_lane(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    assert resolve_lane(registry, 221) == "race"
    assert resolve_lane(registry, 227) == "race"  # legacy
    assert resolve_lane(registry, 225) == "perf"  # legacy
    assert resolve_lane(registry, 250) == "perf"
    assert resolve_lane(registry, 999) is None


def test_which_owns_resolves_paths_by_lane_globs(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    assert which_owns(registry, "tests/race/runner.py") == ["race"]
    assert which_owns(registry, "tests/performance/runner.py") == ["perf"]
    assert which_owns(registry, "backend/app/main.py") == []


def test_excluded_ids_fall_to_the_lane_that_owns_them(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    assert resolve_lane(registry, 224) == "race"
    assert resolve_lane(registry, 225) == "perf"
    assert resolve_lane(registry, 226) == "perf"
    assert resolve_lane(registry, 227) == "race"


def test_spec_branches_map_to_a_lane_by_glob(tmp_path: Path) -> None:
    text = REGISTRY.replace(
        "    journal: docs/ops/journal/race.md",
        '    branches: ["feature/SPEC-0036-*"]\n    journal: docs/ops/journal/race.md',
    )
    registry = _registry(tmp_path, text)
    assert lane_for_branch(registry, "feature/SPEC-0036-race-hunting") == "race"
    assert lane_for_branch(registry, "feature/TASK-0221-x") == "race"
    assert lane_for_branch(registry, "feature/unknown") is None


def test_branch_names_yield_the_task_id() -> None:
    assert parse_task_id("feature/TASK-0219-race-harness") == 219
    assert parse_task_id("docs/TASK-0210-ac3-evidence") == 210
    assert parse_task_id("develop") is None


def test_check_flags_a_file_owned_by_another_lane(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    result = classify(
        registry,
        lane="race",
        task_id=221,
        changed=["tests/race/runner.py", "tests/performance/runner.py"],
    )
    assert not result.ok
    assert any(
        "perf" in error and "tests/performance/runner.py" in error for error in result.errors
    )


def test_check_accepts_own_paths_and_warns_on_shared_ones(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    result = classify(
        registry,
        lane="race",
        task_id=221,
        changed=["tests/race/runner.py", "PROJECT_STATUS.md", "Makefile.unknown"],
    )
    assert result.ok
    assert any("shared" in warning for warning in result.warnings)
    assert any("unowned" in warning for warning in result.warnings)


def test_neutral_paths_are_silent(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    result = classify(
        registry, lane="race", task_id=221, changed=["tasks/TASK-0221-x.md", "docs/drafts/idea.md"]
    )
    assert result.ok
    assert result.warnings == []


def test_task_outside_the_lane_range_is_an_error(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    result = classify(registry, lane="race", task_id=245, changed=["tests/race/runner.py"])
    assert not result.ok
    assert any("range" in error for error in result.errors)


def test_unknown_lane_is_reported_with_the_known_ones(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(LaneError, match="race"):
        classify(registry, lane="ghost", task_id=221, changed=[])


def test_shared_files_are_declared_once(tmp_path: Path) -> None:
    bad = REGISTRY.replace("  - AGENTS.md\n", "  - PROJECT_STATUS.md\n")
    with pytest.raises(LaneError, match="duplicate"):
        _registry(tmp_path, bad)
