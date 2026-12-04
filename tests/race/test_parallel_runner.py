"""Opt-in parallelism of hypotheses (TASK-0341, SPEC-0036 §2.4).

Nightly is minutes of mostly waiting; two probes can run side by side without
sharing data. But a verdict is worth more than seconds: the default stays 1,
the cap is 4, findings keep the declared order, and the run budget still
decides when no new hypothesis starts.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race import history, runner  # noqa: E402


def _finding(probe: str, verdict: str = "clean") -> runner.Finding:
    return runner.Finding(
        fingerprint=f"fp-{probe}",
        class_="T1",
        area="delivery",
        endpoint="/projects",
        oracle="O1",
        reproducibility="0/5",
        verdict=verdict,
        severity="high",
        detail="fine",
        repro_path="",
        probe=probe,
    )


def _selected(count: int) -> list[SimpleNamespace]:
    return [
        SimpleNamespace(id=f"probe-{index}", repeats=1, profile="smoke") for index in range(count)
    ]


def _install(
    monkeypatch, delays=None, active: dict | None = None, peak: dict | None = None
) -> None:
    """Replace the real probe with a controllable coroutine."""
    state = active if active is not None else {"now": 0}
    top = peak if peak is not None else {"max": 0}

    async def fake(hypothesis, ctx, run_dir) -> runner.Finding:
        state["now"] += 1
        top["max"] = max(top["max"], state["now"])
        delay = (delays or {}).get(hypothesis.id, 0.02)
        try:
            await asyncio.sleep(delay)
        finally:
            state["now"] -= 1
        return _finding(hypothesis.id)

    monkeypatch.setattr(runner, "run_hypothesis", fake)


def _execute(selected, *, parallel: int, budget: float, tmp_path: Path):
    return asyncio.run(
        runner._execute(
            selected,
            ctx=None,
            run_dir=tmp_path,
            started=time.monotonic(),
            budget=budget,
            parallel=parallel,
        )
    )


def test_no_more_than_the_limit_runs_at_once(monkeypatch, tmp_path: Path) -> None:
    peak = {"max": 0}
    _install(monkeypatch, peak=peak)

    findings, skipped = _execute(_selected(6), parallel=2, budget=60.0, tmp_path=tmp_path)

    assert peak["max"] == 2, "two workers must overlap, three must never run"
    assert len(findings) == 6
    assert skipped == []


def test_the_default_single_lane_is_strictly_sequential(monkeypatch, tmp_path: Path) -> None:
    peak = {"max": 0}
    _install(monkeypatch, peak=peak)

    findings, _ = _execute(_selected(4), parallel=1, budget=60.0, tmp_path=tmp_path)

    assert peak["max"] == 1, "a verdict is worth more than seconds — one lane must not overlap"
    assert len(findings) == 4


def test_findings_keep_the_declared_order_whatever_the_finish_order(
    monkeypatch, tmp_path: Path
) -> None:
    # The first probe is the slowest: completion order is the reverse of selected.
    _install(monkeypatch, delays={"probe-0": 0.06, "probe-1": 0.04, "probe-2": 0.02})

    findings, _ = _execute(_selected(3), parallel=3, budget=60.0, tmp_path=tmp_path)

    assert [f.probe for f in findings] == ["probe-0", "probe-1", "probe-2"]


def test_a_spent_budget_starts_nothing(monkeypatch, tmp_path: Path) -> None:
    _install(monkeypatch)

    findings, skipped = _execute(_selected(3), parallel=2, budget=0.0, tmp_path=tmp_path)

    assert findings == []
    assert skipped == ["probe-0", "probe-1", "probe-2"]


def test_the_budget_is_checked_before_each_new_hypothesis(monkeypatch, tmp_path: Path) -> None:
    _install(monkeypatch, delays={"probe-0": 0.15, "probe-1": 0.15})

    findings, skipped = _execute(_selected(3), parallel=1, budget=0.05, tmp_path=tmp_path)

    assert [f.probe for f in findings] == ["probe-0"], (
        "the probe already running may finish; the next one must not start"
    )
    assert skipped == ["probe-1", "probe-2"], "skipped ids keep the declared order"


def test_the_parallel_setting_defaults_to_one_and_is_capped(monkeypatch) -> None:
    monkeypatch.delenv("RACE_PARALLEL", raising=False)
    assert runner.parallel_hypotheses() == 1

    monkeypatch.setenv("RACE_PARALLEL", "3")
    assert runner.parallel_hypotheses() == 3

    monkeypatch.setenv("RACE_PARALLEL", "9")
    assert runner.parallel_hypotheses() == runner.MAX_PARALLEL == 4

    monkeypatch.setenv("RACE_PARALLEL", "0")
    assert runner.parallel_hypotheses() == 1

    monkeypatch.setenv("RACE_PARALLEL", "many")
    assert runner.parallel_hypotheses() == 1


def test_the_run_wires_parallelism_and_keeps_the_report_in_order(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(runner, "RESULTS_ROOT", tmp_path)
    monkeypatch.setenv("RACE_BASE_URL", "http://localhost:1")
    monkeypatch.setenv("RACE_PARALLEL", "3")
    monkeypatch.delenv("RACE_PUSHGATEWAY_URL", raising=False)
    _install(monkeypatch, delays={"delivery-t5-component-double-submit": 0.03})

    async def _healthy(ctx) -> bool:
        return True

    async def _auth(client, ctx) -> None:
        return None

    monkeypatch.setattr(runner, "health_ok", _healthy)
    monkeypatch.setattr(runner, "authenticate", _auth)

    selected = [
        h.id for h in runner.load_hypotheses() if h.klass in runner.PROFILE_CLASSES["smoke"]
    ]
    previous = tmp_path / history.HISTORY_NAME
    history.append_run(
        history.run_record(
            run_id="20261203T100000Z-smoke",
            profile="smoke",
            duration_s=9.0,
            outcome="ran",
            skipped=[],
            findings=[
                {"probe": probe, "class": "T1", "verdict": "bug", "reproducibility": "5/5"}
                for probe in selected
            ],
        ),
        previous,
    )

    assert asyncio.run(runner.run("smoke", None, None)) == 0

    report = json.loads(next(tmp_path.glob("*/findings.json")).read_text())
    assert [f["probe"] for f in report["findings"]] == selected
    assert report["history"]["window"] == history.HISTORY_WINDOW
    assert report["history"]["probes"][selected[0]] == {"runs": 1, "last_verdicts": ["bug"]}
    assert len(history.read_runs(previous)) == 2, "the run must leave its own history line behind"
