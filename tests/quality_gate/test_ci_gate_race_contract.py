"""CI contract for the race suite inside `quality:gate` (TASK-0223).

SPEC-0036 D2: the gate runs the smoke subset of the race contour (T1/T4/T5)
against its own ephemeral stack, reports it like the other three suites, and
goes red only on a confirmed bug — an `env` run (stand unreachable, login
failed) is report-only, a flake never gates.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

CI_PATH = REPO_ROOT / ".gitlab-ci.yml"
RACE_RUN = "tests/race/runner.py --profile smoke"


@pytest.fixture(scope="module")
def gate() -> dict:
    ci = yaml.safe_load(CI_PATH.read_text())
    assert "quality:gate" in ci, "CI job 'quality:gate' is absent"
    return ci["quality:gate"]


def _script(gate: dict) -> str:
    return "\n".join(str(line) for line in gate["script"])


def test_gate_runs_the_race_smoke_subset_against_its_own_stack(gate: dict) -> None:
    script = _script(gate)
    assert RACE_RUN in script, "the gate does not run the race contour"
    assert "--report" in script.split(RACE_RUN, 1)[1].splitlines()[0], (
        "the race run must write findings.json for the aggregate step"
    )
    variables = gate["variables"]
    assert variables["RACE_BASE_URL"] == "http://app:8080", "probes must target the gate stack"
    assert variables["RACE_EMAIL"], "the race runner needs the seeded account"
    assert variables["RACE_PASSWORD"], "the race runner needs the seeded password"


def test_race_rc_is_collected_and_reported(gate: dict) -> None:
    script = _script(gate)
    assert "RC_RACE=0" in script, "RC_RACE is not initialised with the other RCs"
    assert "race=$RC_RACE" in script, "the verdict line must name the race suite"


def test_only_a_confirmed_bug_gates(gate: dict) -> None:
    """exit 1 = confirmed bug; exit 2 = env (stand/login) is report-only."""
    script = _script(gate)
    assert 'if [ "$RC_RACE" -eq 1 ]' in script, (
        "the gate must take RC_RACE=1 only — an env run (2) may not block a merge"
    )


def test_race_results_reach_the_artifacts(gate: dict) -> None:
    paths = gate["artifacts"]["paths"]
    assert any("tests/race/results" in str(p) for p in paths), (
        "findings.json and repro.sh must be downloadable from a red gate"
    )


def test_a_failed_race_run_keeps_the_app_logs(gate: dict) -> None:
    """TASK-0303's log capture must fire for a red race run too."""
    script = _script(gate)
    capture = [line for line in script.splitlines() if '!= "000000' in line or '!= "00000' in line]
    assert capture, "the app-log capture condition is missing"
    assert "RC_RACE" in capture[0], "a red race run would leave no app log behind"


def test_the_gate_race_run_notifies_after_the_logs(gate: dict) -> None:
    """TASK-0220/0295: the issue must carry the traceback, so notify follows capture."""
    script = _script(gate)
    assert "--notify-run" in script, "the owner is never told about a merge-time race"
    logs_at = script.index("app-${CI_JOB_ID}.log")
    notify_at = script.index("--notify-run")
    assert logs_at < notify_at, "notify before the capture would ship an issue without logs"
    assert "|| true" in script[notify_at:].splitlines()[0], "delivery must stay best-effort"


def test_the_contour_unit_tests_run_with_the_reporter_tests(gate: dict) -> None:
    """TASK-0220: a red oracle must fail a merge, not wait for a live hunt.

    `tests/race` is not under `testpaths` (backend/tests), so the only place
    its unit tests can run is the gate's first step — pin it.
    """
    script = _script(gate)
    assert "python -m pytest tests/quality_gate tests/race" in script, (
        "the gate does not run the contour's unit tests"
    )
