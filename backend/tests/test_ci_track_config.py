"""Track/spike CI contract — TASK-0196 (SPEC-0032, DESIGN-0032).

Long-lived ``track/<epic>`` branches need their own pipeline and a promotion
gate; ``spike/<topic>`` branches are cheap and disposable. The checks below
pin the YAML contract so a refactor cannot silently remove the gate.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[2]
_CI = yaml.safe_load((_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8"))
_TRACK = "/^track\\//"
_SPIKE = "/^spike\\//"
_PROMOTE_NEEDS = {
    "sync:check",
    "backend:lint",
    "backend:typecheck",
    "backend:test",
    "backend:migrations",
}


def _rules(job: dict) -> list[dict]:
    return list(job.get("rules", []))


def _if_values(job: dict) -> str:
    return "\n".join(str(rule.get("if", "")) for rule in _rules(job))


def test_promote_stage_sits_between_quality_and_build() -> None:
    stages = _CI["stages"]
    assert "promote" in stages
    assert stages.index("quality") < stages.index("promote") < stages.index("build")


def test_workflow_runs_track_and_spike_pushes() -> None:
    rules = _CI["workflow"]["rules"]
    conditions = "\n".join(str(rule.get("if", "")) for rule in rules)
    assert _TRACK in conditions, "track/* pushes must create a pipeline"
    assert _SPIKE in conditions, "spike/* pushes must create a pipeline"
    # Mainstream and MR behaviour stays untouched.
    assert '== "develop"' in conditions and '== "main"' in conditions
    assert "merge_request_event" in conditions


def test_track_push_runs_lint_and_tests_but_not_the_heavy_gate() -> None:
    for name in ("backend:lint", "backend:typecheck", "backend:test", "backend:migrations"):
        assert _TRACK in _if_values(_CI[name]), f"{name} must run on track pushes"
    assert _TRACK not in _if_values(_CI["quality:gate"]), "heavy gate stays develop-only"


def test_spike_push_runs_lint_only() -> None:
    for name in ("backend:lint", "backend:typecheck"):
        assert _SPIKE in _if_values(_CI[name])
    for name in ("backend:test", "backend:migrations"):
        assert _SPIKE not in _if_values(_CI[name])
    assert _SPIKE not in _if_values(_CI["quality:gate"])


def test_promote_slice_is_a_blocking_manual_gate() -> None:
    job = _CI["promote:slice"]
    assert job["stage"] == "promote"
    assert job["when"] == "manual"
    assert job["allow_failure"] is False
    assert job["interruptible"] is False
    assert set(job["needs"]) == _PROMOTE_NEEDS
    assert not any("frontend" in need for need in job["needs"]), (
        "frontend jobs are changes:-filtered and may be absent"
    )
    conditions = _if_values(job)
    assert "merge_request_event" in conditions and _TRACK in conditions
    assert "scripts/ci/track-sync.sh" in "\n".join(str(line) for line in job["script"])


def test_sync_check_jobs_use_full_history_and_correct_trigger() -> None:
    blocking = _CI["sync:check"]
    assert blocking["stage"] == "lint"
    assert str(blocking["variables"]["GIT_DEPTH"]) == "0"
    assert blocking.get("allow_failure") is not True
    assert "merge_request_event" in _if_values(blocking) and _TRACK in _if_values(blocking)

    advisory = _CI["sync:check:track"]
    assert advisory["stage"] == "lint"
    assert str(advisory["variables"]["GIT_DEPTH"]) == "0"
    assert advisory["allow_failure"] is True
    assert _TRACK in _if_values(advisory)
    for job in (blocking, advisory):
        assert "scripts/ci/track-sync.sh" in "\n".join(str(line) for line in job["script"])


def test_sync_jobs_trust_the_runner_checkout() -> None:
    """The job container runs as another UID than the checkout owner.

    Git then refuses every command with "dubious ownership" (exit 128), so the
    gate fails before measuring anything.
    """
    for name in ("sync:check", "sync:check:track", "promote:slice"):
        before = "\n".join(str(line) for line in _CI[name].get("before_script", []))
        assert 'safe.directory "$CI_PROJECT_DIR"' in before, f"{name}: missing safe.directory"


def test_no_new_scheduled_jobs() -> None:
    scheduled = {
        name
        for name, job in _CI.items()
        if ":" in name and isinstance(job, dict) and "schedule" in _if_values(job)
    }
    assert scheduled == {"quality:gate"}, f"unexpected scheduled jobs: {scheduled}"


def test_track_sync_self_test_passes() -> None:
    script = _ROOT / "scripts" / "ci" / "track-sync.sh"
    assert script.is_file(), "scripts/ci/track-sync.sh is missing"
    result = subprocess.run(
        ["bash", str(script), "--self-test"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "self-test: 3/3" in result.stdout
