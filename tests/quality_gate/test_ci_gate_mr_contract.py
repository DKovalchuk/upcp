"""CI contract for the opt-in MR tier `gate:mr` (SPEC-0037 / TASK-0229).

RED PHASE: `.gitlab-ci.yml` has no `gate:mr` job.

The contract: a labelled MR (`gate:full`) runs the same gate script as
`quality:gate` on the MR commit, blocks merge on red, is not cancelled by a
new push, and does not appear at all without the label.
"""

from __future__ import annotations

import re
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


def _job(ci: dict, name: str) -> dict:
    assert name in ci, f"CI job '{name}' is absent"
    return ci[name]


def _resolved(ci: dict, name: str) -> dict:
    """Resolve a single-level `extends` the way GitLab merges jobs."""
    job = dict(_job(ci, name))
    parent = job.get("extends")
    if isinstance(parent, str):
        merged = dict(_job(ci, parent))
        merged.update(job)
        return merged
    return job


def _label_rule(job: dict) -> dict:
    for rule in job.get("rules") or []:
        if "gate:full" in str(rule.get("if", "")):
            return rule
    pytest.fail("no rule mentions gate:full")


def _label_regex(rule: dict) -> re.Pattern[str]:
    match = re.search(r"/(.*)/", str(rule.get("if", "")))
    assert match, "label rule has no /regex/"
    return re.compile(match.group(1))


def test_gate_mr_extends_the_existing_gate(ci: dict):
    job = _job(ci, "gate:mr")
    assert job.get("extends") == "quality:gate", "the script must be shared, not copied"
    assert job.get("stage", "quality") == "quality"


def test_gate_mr_is_opt_in_and_blocking(ci: dict):
    job = _resolved(ci, "gate:mr")
    rule = _label_rule(job)
    expr = str(rule.get("if", ""))
    assert "merge_request_event" in expr
    assert rule.get("variables", {}).get("QUALITY_PROFILE") == "quick"
    assert job.get("allow_failure") is False
    assert job.get("interruptible") is False, "a push must not cancel a labelled gate"
    assert job.get("resource_group") == "quality-gate"
    assert job.get("needs") == [], "the gate builds its own stack"


def test_label_regex_is_anchored(ci: dict):
    pattern = _label_regex(_label_rule(_job(ci, "gate:mr")))
    for label in ("gate:full", "bug, gate:full", "gate:full,backend"):
        assert pattern.search(label), f"{label!r} must match"
    for label in ("gate:full-ish", "not-gate:full", "gate:fuller", "gate:full_backup"):
        assert not pattern.search(label), f"{label!r} must not match"


def test_develop_gate_rules_are_unchanged(ci: dict):
    job = _job(ci, "quality:gate")
    rules = job.get("rules") or []
    assert any(
        rule.get("if") == '$CI_PIPELINE_SOURCE == "schedule"'
        and rule.get("variables", {}).get("QUALITY_PROFILE") == "full"
        for rule in rules
    ), "nightly full profile must stay"
    assert any(rule.get("if") == '$CI_COMMIT_BRANCH == "develop"' for rule in rules), (
        "develop gate must stay"
    )
    assert job.get("allow_failure") is False


def test_gate_mr_cannot_run_outside_merge_requests():
    ci = yaml.safe_load(CI_PATH.read_text())
    expr = str(_label_rule(_job(ci, "gate:mr")).get("if", ""))
    assert "merge_request_event" in expr, "branch pushes must not start the MR tier"
