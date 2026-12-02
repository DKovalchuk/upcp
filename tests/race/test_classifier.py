"""Noise floor of the race classifier (TASK-0296).

Five repeats are too few to tell a rare defect from a stand hiccup: a single
violation is a lead, not a finding. The contour therefore grows the sample
before it speaks, and only a reproduced violation becomes an issue.

`flake` is not silence — it stays in findings.json and in the run log.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race import runner  # noqa: E402
from race.contract import Verdict  # noqa: E402


def ok() -> Verdict:
    return Verdict(True, "fine")


def bad(detail: str = "violated") -> Verdict:
    return Verdict(False, detail)


def env() -> Verdict:
    return Verdict(False, "transport error: gone", env=True)


class _Ctx:
    def retries_for(self, repeats: int, profile: str) -> int:
        return repeats


def test_one_violation_in_five_is_a_flake() -> None:
    assert runner.classify([bad(), ok(), ok(), ok(), ok()]) == "flake"


def test_one_violation_in_ten_is_still_a_flake() -> None:
    assert runner.classify([bad()] + [ok()] * 9) == "flake"


def test_two_violations_in_ten_are_a_probabilistic_bug() -> None:
    assert runner.classify([bad(), bad()] + [ok()] * 8) == "probabilistic bug"


def test_three_of_five_is_a_probabilistic_bug() -> None:
    assert runner.classify([bad(), bad(), bad(), ok(), ok()]) == "probabilistic bug"


def test_every_attempt_violated_is_a_bug() -> None:
    assert runner.classify([bad()] * 5) == "bug"


def test_all_conclusive_attempts_violated_is_a_bug_despite_env_noise() -> None:
    assert runner.classify([bad(), bad(), bad(), env(), env()]) == "bug"


def test_a_single_conclusive_violation_among_env_noise_is_a_flake() -> None:
    assert runner.classify([bad(), env(), env(), env(), env()]) == "flake"


def test_nothing_came_back_is_env() -> None:
    assert runner.classify([env(), env()]) == "env"
    assert runner.classify([]) == "env"


def test_all_clean_is_clean() -> None:
    assert runner.classify([ok(), ok()]) == "clean"


def test_evidence_grows_after_a_violation() -> None:
    assert runner.needs_more_evidence([bad(), ok(), ok(), ok(), ok()]) is True
    assert runner.needs_more_evidence([bad(), bad()] + [ok()] * 8) is False


def test_a_deterministically_broken_probe_is_not_extended() -> None:
    assert runner.needs_more_evidence([bad()] * 5) is False


def test_a_clean_probe_is_not_extended() -> None:
    assert runner.needs_more_evidence([ok()] * 5) is False


def test_judge_extends_the_sample_after_the_first_violation() -> None:
    calls = {"n": 0}

    async def attempt() -> Verdict:
        calls["n"] += 1
        return bad() if calls["n"] <= 2 else ok()

    hypothesis = SimpleNamespace(repeats=5, profile="nightly")
    verdicts = asyncio.run(runner._judge(hypothesis, _Ctx(), attempt, timeout=1.0))

    assert len(verdicts) == 10, "5 repeats were too few to judge"
    assert runner.classify(verdicts) == "probabilistic bug"


def test_a_clean_hypothesis_keeps_its_five_repeats() -> None:
    async def attempt() -> Verdict:
        return ok()

    hypothesis = SimpleNamespace(repeats=5, profile="nightly")
    verdicts = asyncio.run(runner._judge(hypothesis, _Ctx(), attempt, timeout=1.0))

    assert len(verdicts) == 5


def test_a_deterministic_failure_keeps_its_five_repeats() -> None:
    async def attempt() -> Verdict:
        return bad()

    hypothesis = SimpleNamespace(repeats=5, profile="nightly")
    verdicts = asyncio.run(runner._judge(hypothesis, _Ctx(), attempt, timeout=1.0))

    assert len(verdicts) == 5
    assert runner.classify(verdicts) == "bug"


def test_the_detail_prefers_a_real_violation_over_transport_noise() -> None:
    verdicts = [env(), bad("O5: 2 winners among 8"), ok()]
    detail, reproducibility = runner._detail_and_rate(verdicts)
    assert detail == "O5: 2 winners among 8"
    assert reproducibility == "1/3"
