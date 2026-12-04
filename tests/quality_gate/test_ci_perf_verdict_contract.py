"""CI contract for the advisory `perf:verdict` job (SPEC-0035 / TASK-0214).

RED PHASE: `.gitlab-ci.yml` has no `perf:verdict` job — all tests fail.
The contract: the job is advisory, consumes gate artifacts, and serves both
the develop (verdict profile) and nightly (load profile) tiers.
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


@pytest.fixture(scope="module")
def ci() -> dict:
    return yaml.safe_load(CI_PATH.read_text())


def _job(ci: dict) -> dict:
    assert "perf:verdict" in ci, "CI job 'perf:verdict' is absent"
    return ci["perf:verdict"]


def _needs_entries(job: dict) -> list[dict]:
    needs = job.get("needs") or []
    return [n if isinstance(n, dict) else {"job": n} for n in needs]


def test_job_needs_gate_artifacts(ci: dict):
    job = _job(ci)
    entries = _needs_entries(job)
    gate = [n for n in entries if n.get("job") == "quality:gate"]
    assert gate, "perf:verdict must need quality:gate"
    assert gate[0].get("artifacts") is True, "gate artifacts must be downloaded"


def test_job_is_advisory(ci: dict):
    job = _job(ci)
    assert job.get("allow_failure") is True, "perf:verdict must stay advisory"


def test_job_rules_cover_develop_and_schedule(ci: dict):
    rules = _job(ci).get("rules") or []
    schedule_vars = [
        r.get("variables", {}) for r in rules
        if r.get("if") and "schedule" in r["if"]
    ]
    develop_rules = [
        r for r in rules if r.get("if") and "develop" in str(r.get("if"))
    ]
    assert schedule_vars, "no schedule rule"
    assert any(v.get("PROFILE") == "load" for v in schedule_vars), \
        "schedule tier must run the load profile"
    assert develop_rules, "no develop rule"
    develop_vars = [r.get("variables", {}) for r in develop_rules]
    assert any(v.get("PROFILE") == "verdict" for v in develop_vars), \
        "develop tier must run the verdict profile"


def test_job_retains_verdict_and_history_artifacts(ci: dict):
    artifacts = _job(ci).get("artifacts") or {}
    paths = artifacts.get("paths") or []
    for required in ("perf-verdict.json", "perf-verdict.md", "perf-history.json"):
        assert required in paths, f"missing artifact path {required}"
    assert artifacts.get("when") == "always"
    assert "90" in str(artifacts.get("expire_in", "")), "history needs 90-day retention"


def test_gate_rc_does_not_include_verdict(ci: dict):
    script = "\n".join(ci["quality:gate"].get("script") or [])
    assert "perf:verdict" not in script
    assert "RC_VERDICT" not in script


def test_gate_quick_tier_runs_the_verdict_profile(ci: dict):
    """The gate's measurement and the job's label must not diverge (D4)."""
    script = "\n".join(ci["quality:gate"].get("script") or [])
    assert "PERF_P=verdict" in script, "quick gate must run the verdict profile"
    assert "PERF_P=smoke" not in script, "smoke is not the per-merge measurement"
