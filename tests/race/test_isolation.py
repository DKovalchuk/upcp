"""Timeout and failure isolation for race hypotheses (TASK-0297).

One hung scenario must not eat the nightly job, and one broken scenario must
not cancel the other probes: both become `env` verdicts and the run goes on.
The run itself is bounded by a budget, and a partial run says so instead of
looking complete.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race import explain, notify, runner  # noqa: E402
from race.contract import Verdict  # noqa: E402


class _Ctx:
    def retries_for(self, repeats: int, profile: str) -> int:
        return repeats


async def _hang() -> Verdict:
    await asyncio.sleep(10)
    return Verdict(True, "never reached")


async def _crash() -> Verdict:
    raise RuntimeError("scenario bug")


async def _ok() -> Verdict:
    return Verdict(True, "fine")


def test_a_hung_attempt_times_out_as_env() -> None:
    hypothesis = SimpleNamespace(repeats=2, profile="nightly")

    verdicts = asyncio.run(runner._judge(hypothesis, _Ctx(), _hang, timeout=0.05))

    assert len(verdicts) == 2
    assert all(v.env for v in verdicts)
    assert "timeout" in verdicts[0].detail
    assert runner.classify(verdicts) == "env"


def test_a_crashing_attempt_is_isolated() -> None:
    hypothesis = SimpleNamespace(repeats=2, profile="nightly")

    verdicts = asyncio.run(runner._judge(hypothesis, _Ctx(), _crash, timeout=1.0))

    assert len(verdicts) == 2
    assert all(v.env for v in verdicts)
    assert "scenario crashed" in verdicts[0].detail


def test_a_slow_but_answered_attempt_is_judged_normally() -> None:
    hypothesis = SimpleNamespace(repeats=2, profile="nightly")

    verdicts = asyncio.run(runner._judge(hypothesis, _Ctx(), _ok, timeout=1.0))

    assert runner.classify(verdicts) == "clean"


def test_a_spent_budget_writes_a_partial_report(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(runner, "RESULTS_ROOT", tmp_path)
    monkeypatch.setattr(runner, "run_budget", lambda: 0.0)
    monkeypatch.setenv("RACE_BASE_URL", "http://localhost:1")

    async def _healthy(ctx) -> bool:
        return True

    async def _auth(client, ctx) -> None:
        return None

    monkeypatch.setattr(runner, "health_ok", _healthy)
    monkeypatch.setattr(runner, "authenticate", _auth)

    assert asyncio.run(runner.run("smoke", None, None)) == 0

    report = json.loads(next(tmp_path.glob("*/findings.json")).read_text())
    assert report["outcome"] == "budget_exhausted"
    assert report["skipped_hypotheses"], "the report must say what was not checked"
    assert report["findings"] == []


def test_a_finding_outranks_a_budget_exhausted_run() -> None:
    report = {
        "outcome": "budget_exhausted",
        "skipped_hypotheses": ["delivery-t4-project-slug"],
        "findings": [{"class": "T6", "oracle": "O5", "verdict": "probabilistic bug"}],
    }
    assert notify.notify_reason(report) == "finding"


def test_a_budget_exhausted_run_is_news_without_an_issue() -> None:
    report = {
        "run_id": "20261202T170000Z-nightly",
        "profile": "nightly",
        "outcome": "budget_exhausted",
        "base_url": "http://localhost:38085",
        "skipped_hypotheses": ["a", "b"],
        "findings": [],
    }

    assert notify.notify_reason(report) == "env"
    message = notify.build_message(report)
    assert "бюджет" in message.lower()
    assert "не проверено" in message.lower()
    assert "Issue не создавался" in message


def test_env_explanation_knows_the_budget() -> None:
    text = explain.env_explanation({"outcome": "budget_exhausted"}).lower()
    assert "бюджет" in text
