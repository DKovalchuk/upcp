"""CI contract for the nightly / on-demand race hunt (TASK-0222).

SPEC-0036 D2: the full taxonomy runs on a schedule against an isolated stack.
D8: on-demand runs go through `web` or `trigger`. The verdict is the runner's
exit code, printed as `RC_RACE` — a nightly finding must leave a red job with
its artifact, but must never block a merge (that is `quality:gate`).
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
JOB = "race:hunt"


@pytest.fixture(scope="module")
def ci() -> dict:
    return yaml.safe_load(CI_PATH.read_text())


@pytest.fixture(scope="module")
def job(ci: dict) -> dict:
    assert JOB in ci, f"CI job {JOB!r} is absent"
    return ci[JOB]


def _script(job: dict) -> str:
    return "\n".join(str(line) for line in job["script"])


def _env_file(name: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (REPO_ROOT / name).read_text().splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def test_on_demand_is_a_manual_job_not_a_separate_pipeline(ci: dict, job: dict) -> None:
    """D8 fallback, measured: a web/api pipeline on develop re-runs every develop
    job (pipeline 745: 19 jobs and no race:hunt), so on-demand is a ▶ button."""
    manual = [rule for rule in job["rules"] if rule.get("when") == "manual"]
    assert len(manual) == 1, f"expected one manual rule, got {job['rules']}"
    assert 'CI_COMMIT_BRANCH == "develop"' in manual[0]["if"]
    workflow_sources = " ".join(str(rule.get("if", "")) for rule in ci["workflow"]["rules"])
    for source in ("web", "trigger", "api"):
        assert f'CI_PIPELINE_SOURCE == "{source}"' not in workflow_sources, (
            f"{source} pipelines would drag the whole develop rule set in"
        )


def test_hunt_runs_the_nightly_taxonomy(job: dict) -> None:
    script = _script(job)
    assert job["variables"]["RACE_PROFILE"] == "nightly"
    assert 'tests/race/runner.py --profile "$RACE_PROFILE" --report' in script


def test_hunt_runs_only_on_schedule_or_when_played(ci: dict, job: dict) -> None:
    """AC5: no MR rule, and on develop the job is manual — a merge pays nothing."""
    rules = job["rules"]
    assert len(rules) == 2, f"unexpected rules: {rules}"
    assert rules[0]["if"] == '$CI_PIPELINE_SOURCE == "schedule"'
    assert "when" not in rules[0], "the nightly run must start by itself"
    assert rules[1]["when"] == "manual" and 'CI_COMMIT_BRANCH == "develop"' in rules[1]["if"]
    assert not any("merge_request" in str(rule) for rule in rules)


def test_the_verdict_is_not_masked(job: dict) -> None:
    """AC1: the code is echoed and carried out; allow_failure colours the job, not the log."""
    script = _script(job)
    assert 'echo "RC_RACE=$RC_RACE' in script
    assert "exit $RC_RACE" in script
    runner_lines = [
        line for line in script.splitlines() if "tests/race/runner.py --profile" in line
    ]
    assert runner_lines and all("|| true" not in line for line in runner_lines), (
        "the verdict run itself must never be masked"
    )
    assert job["allow_failure"] is True, "a nightly must not block the pipeline"


def test_hunt_builds_its_own_stack(ci: dict, job: dict) -> None:
    """AC3: own compose project and port lane; exclusivity via the gate's group."""
    assert job["variables"]["COMPOSE_PROJECT_NAME"] == "upcp-race-ci"
    assert job["variables"]["COMPOSE_FILE"] == "docker-compose.test.yml"
    assert ci["quality:gate"]["variables"]["COMPOSE_PROJECT_NAME"] != "upcp-race-ci"
    assert job["resource_group"] == ci["quality:gate"]["resource_group"], (
        "two heavy ephemeral stacks must never run at once on this host"
    )
    script = _script(job)
    assert script.count("--env-file .env.race-ci") >= 4, "stack steps must use its own env file"
    own, gate = _env_file(".env.race-ci"), _env_file(".env.ci")
    for key in ("UPCP_PORT_BACKEND", "UPCP_PORT_POSTGRES", "UPCP_PORT_REDIS", "UPCP_PORT_FRONTEND"):
        assert own[key] != gate[key], f"{key} collides with the gate stack"


def test_hunt_notifies_after_the_logs(job: dict) -> None:
    """TASK-0295: the issue ships the app log of the failing run, so the log is
    captured first and the runner is asked to notify about that exact run."""
    script = _script(job)
    assert "--notify-run" in script
    assert script.index("app > tests/race/results/app-hunt.log") < script.index("--notify-run")
    runner_lines = [
        line for line in script.splitlines() if "tests/race/runner.py --profile" in line
    ]
    assert runner_lines and all("--notify" not in line for line in runner_lines), (
        "notifying inside the run would create the issue before its log exists"
    )
    assert "RACE_APP_LOG=tests/race/results/app-hunt.log" in script


def test_the_weekly_canary_is_guarded_and_ordered(job: dict) -> None:
    """TASK-0299: a blind contour looks like a green night, so once a week the
    hunt plants a known defect and requires both halves of the calibration."""
    script = _script(job)
    guard = script.index('[ "$RACE_CANARY" = "1" ]')
    honest = script.index("--expect clean")
    mutate = script.index("canary.py mutate")
    mutant = script.index("--expect bug --notify")
    assert guard < honest < mutate < mutant, (
        "order must be: honest check → mutate → mutant check"
    )
    assert script.index("app > tests/race/results/app-hunt.log") < mutate, (
        "mutating before the honest log capture would poison the finding's app log"
    )
    assert "docker compose --env-file .env.race-ci restart app" in script
    assert "RACE_CANARY != 1" in script, "a normal nightly must skip the canary"


def test_hunt_stays_inside_the_hour_and_keeps_its_artifacts(job: dict) -> None:
    """AC2: bounded run; whatever it found is downloadable."""
    assert job["timeout"] == "1 hour"
    assert job["artifacts"]["when"] == "always"
    assert any("tests/race/results" in str(path) for path in job["artifacts"]["paths"])
    assert "down -v" in "\n".join(str(line) for line in job["after_script"]), (
        "the stack must not outlive the job"
    )
