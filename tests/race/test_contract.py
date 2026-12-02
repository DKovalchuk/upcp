"""Contract of the run context (SPEC-0036, TASK-0219).

The runner signs in once per run: per-repeat logins hit the 5/min login rate
limit (`app/shared/rate_limit.py:28`) and turned a real probe into `env`
(observed 2026-11-14 on the dev stack). These tests pin the contract that
scenarios cannot run unauthenticated and that the token is shared.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race.contract import RunContext  # noqa: E402


def _ctx() -> RunContext:
    return RunContext(base_url="http://localhost:1", email="a@b.c", password="x", seed=1, workers=8)


def test_a_scenario_cannot_run_before_authentication() -> None:
    with pytest.raises(RuntimeError, match="before the runner authenticated"):
        _ctx().auth_headers()


def test_the_token_is_shared_by_every_scenario_in_the_run() -> None:
    ctx = _ctx()
    ctx.token = "issued-once"
    assert ctx.auth_headers() == {"Authorization": "Bearer issued-once"}


def test_env_repeats_do_not_bury_a_violation() -> None:
    from race.contract import Verdict
    from race.runner import classify

    # An env repeat neither counts as a violation nor hides the ones that
    # happened: two conclusive failures out of three attempts stay `bug`
    # (TASK-0296 policy). A single conclusive hit is a lead, not a finding —
    # that floor lives in test_classifier.py.
    verdicts = [
        Verdict(False, "500 after create"),
        Verdict(False, "500 after create"),
        Verdict(False, "transport", env=True),
    ]
    assert classify(verdicts) == "bug"
    assert classify([Verdict(False, "lost", env=True)]) == "env"
    assert classify([Verdict(True, "ok"), Verdict(True, "ok")]) == "clean"


def test_smoke_profile_caps_repeats_but_nightly_keeps_them() -> None:
    ctx = _ctx()
    assert ctx.retries_for(repeats=20, profile="smoke") == 5
    assert ctx.retries_for(repeats=20, profile="nightly") == 20
