"""Lane registry contracts — the parallel-work mechanism (TASK-0300).

A "lane" is an independent stream of work: owned paths, a reserved task-id
range, its own stand, its own journal. The registry is the single source of
truth; `scripts/lane.py` enforces it in CI. These tests pin the mechanism
itself, so it cannot rot into a document nobody follows.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.lane import (  # noqa: E402
    LaneError,
    allocate_slot,
    classify,
    find_slot,
    lane_for_branch,
    load_registry,
    next_free_number,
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


SLOT_REGISTRY = """\
version: 1
lanes:
  demo:
    title: demo
    reserved: [10, 39]
    extra_tasks: [10, 11]
    paths:
      - demo/**
    slots:
      - {range: [12, 21], spec: SPEC-0001}
"""


def test_slots_must_live_inside_the_lane_range(tmp_path: Path) -> None:
    text = SLOT_REGISTRY.replace(
        "{range: [12, 21], spec: SPEC-0001}", "{range: [12, 41], spec: SPEC-0001}"
    )
    with pytest.raises(LaneError, match="outside"):
        _registry(tmp_path, text)


def test_slots_must_not_overlap_each_other(tmp_path: Path) -> None:
    text = SLOT_REGISTRY.replace(
        "      - {range: [12, 21], spec: SPEC-0001}",
        "      - {range: [12, 21], spec: SPEC-0001}\n      - {range: [20, 29], spec: SPEC-0002}",
    )
    with pytest.raises(LaneError, match="overlap"):
        _registry(tmp_path, text)


def test_allocate_slot_skips_spent_numbers_and_existing_slots(tmp_path: Path) -> None:
    registry = _registry(tmp_path, SLOT_REGISTRY)
    assert allocate_slot(registry, "demo", "SPEC-0002") == (30, 39)


def test_allocate_slot_fails_when_the_lane_is_full(tmp_path: Path) -> None:
    text = SLOT_REGISTRY.replace(
        "      - {range: [12, 21], spec: SPEC-0001}",
        "      - {range: [12, 21], spec: SPEC-0001}\n      - {range: [22, 39], spec: SPEC-0002}",
    )
    registry = _registry(tmp_path, text)
    with pytest.raises(LaneError, match="no free slot"):
        allocate_slot(registry, "demo", "SPEC-0003")


def test_next_free_number_inside_a_slot(tmp_path: Path) -> None:
    registry = _registry(tmp_path, SLOT_REGISTRY)
    assert next_free_number(registry, "demo", "SPEC-0001", used={12, 13, 14}) == 15
    assert next_free_number(registry, "demo", "SPEC-0001", used=set()) == 12


def test_find_slot_and_tail_flag(tmp_path: Path) -> None:
    text = SLOT_REGISTRY.replace(
        "      - {range: [12, 21], spec: SPEC-0001}",
        "      - {range: [12, 21], spec: SPEC-0001}\n      - {range: [30, 39], tail: true}",
    )
    registry = _registry(tmp_path, text)
    assert find_slot(registry, "demo", 15).spec == "SPEC-0001"
    assert find_slot(registry, "demo", 35).tail is True
    assert find_slot(registry, "demo", 25) is None


def test_task_spec_must_match_its_slot(tmp_path: Path) -> None:
    registry = _registry(tmp_path, SLOT_REGISTRY)
    result = classify(registry, lane="demo", task_id=15, task_spec="SPEC-0007", changed=[])
    assert not result.ok
    assert any("SPEC-0001" in error and "SPEC-0007" in error for error in result.errors)


def test_allocate_slot_skips_a_slot_inside_the_block(tmp_path: Path) -> None:
    text = """\
version: 1
lanes:
  demo:
    title: demo
    reserved: [10, 29]
    paths:
      - demo/**
    slots:
      - {range: [15, 16], spec: SPEC-0001}
"""
    registry = _registry(tmp_path, text)
    assert allocate_slot(registry, "demo", "SPEC-0002") == (20, 29)


def test_tail_slot_accepts_any_spec_silently(tmp_path: Path) -> None:
    text = SLOT_REGISTRY.replace(
        "      - {range: [12, 21], spec: SPEC-0001}",
        "      - {range: [12, 21], spec: SPEC-0001}\n      - {range: [30, 39], tail: true}",
    )
    registry = _registry(tmp_path, text)
    result = classify(registry, lane="demo", task_id=35, task_spec="SPEC-0009", changed=[])
    assert result.ok
    assert result.warnings == []


def test_a_task_inside_a_slot_without_a_spec_is_a_warning(tmp_path: Path) -> None:
    registry = _registry(tmp_path, SLOT_REGISTRY)
    result = classify(registry, lane="demo", task_id=15, task_spec=None, changed=[])
    assert result.ok
    assert any("Spec:" in warning for warning in result.warnings)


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


def test_lane_list_reminds_about_stand_teardown(capsys) -> None:
    """TASK-0302: the rule is printed, not just documented.

    Pipeline 793 died on a busy host port because a stand outlived its check;
    the reminder lives where a developer looks before raising one.
    """
    from scripts.lane import cmd_list

    registry_path = REPO_ROOT / "parallel" / "lanes.yaml"
    assert cmd_list(argparse.Namespace(registry=registry_path)) == 0
    out = capsys.readouterr().out
    assert "raise it for one check, tear it down right after" in out
    registry = load_registry(registry_path)
    for lane in registry.lanes.values():
        if lane.stand != "none":
            assert f"stand {lane.stand}:" in out, f"no reminder for {lane.stand}"


def test_gate_checks_ports_before_up_and_says_so() -> None:
    """TASK-0302: a stand that cannot start must not read as a quality verdict."""
    script = (REPO_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
    assert "event=stand_port_busy" in script
    assert "this is not a quality verdict" in script
    preflight = script.index("event=stand_port_busy")
    up = script.index("up -d db redis app frontend nginx")
    assert preflight < up, "the port preflight must run before the stack comes up"


# TASK-0304 — the code tree used to belong to nobody: `lane check` said WARN
# "unowned path" and the run stayed green, so a foreign edit of backend code
# was indistinguishable from a legitimate one. `must_own` areas turn that
# silence into an error.

MUST_OWN_REGISTRY = """\
version: 1
must_own:
  - backend/**
lanes:
  platform:
    title: platform
    reserved: [300, 339]
    paths:
      - frontend/**
    stand: none
    journal: docs/ops/journal/platform.md
"""


def _real_registry():  # noqa: ANN202
    return load_registry(REPO_ROOT / "parallel" / "lanes.yaml")


def test_unowned_path_inside_a_must_own_area_is_an_error(tmp_path: Path) -> None:
    registry = _registry(tmp_path, MUST_OWN_REGISTRY)
    result = classify(registry, lane="platform", task_id=301, changed=["backend/app/x.py"])
    assert not result.ok
    assert any(
        "backend/app/x.py" in error and "must-own area (backend/**)" in error
        for error in result.errors
    )


def test_unowned_path_outside_a_must_own_area_stays_a_warning(tmp_path: Path) -> None:
    registry = _registry(tmp_path, MUST_OWN_REGISTRY)
    result = classify(registry, lane="platform", task_id=301, changed=["Makefile.unknown"])
    assert result.ok
    assert any("unowned" in warning for warning in result.warnings)


def test_owned_paths_inside_a_must_own_area_are_silent(tmp_path: Path) -> None:
    registry = _registry(tmp_path, MUST_OWN_REGISTRY)
    result = classify(registry, lane="platform", task_id=301, changed=["frontend/src/app.tsx"])
    assert result.ok
    assert result.warnings == []


def test_real_registry_declares_backend_as_must_own() -> None:
    assert "backend/**" in _real_registry().must_own


def test_real_registry_gives_the_backend_tree_an_owner() -> None:
    """platform owns the folder; a domain lane names the files it changes."""
    registry = _real_registry()
    assert which_owns(registry, "backend/app/projects/service.py") == ["platform"]
    assert which_owns(registry, "backend/tests/test_parallel_lanes.py") == ["platform"]
    assert "race" in which_owns(registry, "backend/app/delivery/service.py")


def test_every_tracked_backend_file_has_an_owner() -> None:
    """No file under backend/** may be unowned — that is the whole point."""
    registry = _real_registry()
    listed = subprocess.run(
        ["git", "ls-files", "backend"], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    if listed.returncode != 0:
        pytest.skip("git ls-files is unavailable — cannot enumerate backend files")
    files = [line for line in listed.stdout.splitlines() if line]
    assert len(files) > 100, "backend/** looks empty — the guard would be vacuous"
    assert [path for path in files if not which_owns(registry, path)] == []


def test_a_domain_lane_may_edit_a_file_it_names_beside_the_folder_owner() -> None:
    registry = _real_registry()
    mine = classify(registry, lane="race", task_id=291, changed=["backend/app/delivery/service.py"])
    assert mine.ok, mine.errors
    foreign = classify(
        registry, lane="perf", task_id=250, changed=["backend/app/delivery/service.py"]
    )
    assert not foreign.ok
    assert any("delivery/service.py" in error for error in foreign.errors)
