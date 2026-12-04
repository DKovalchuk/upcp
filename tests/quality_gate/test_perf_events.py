"""Tests for deterministic perf events (TASK-0305).

An event is material regression + enough samples, or the same SLO broken on
two consecutive runs. Cooldown and fingerprints prevent report storms.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import perf_events as E  # noqa: E402

NOW = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)


def pack(
    *,
    pipeline_id: int = 700,
    verdict: str = "regressed",
    deltas: list[dict] | None = None,
    scenarios: list[dict] | None = None,
    aggregate: dict | None = None,
) -> dict:
    return {
        "pipeline_id": pipeline_id,
        "profile": "verdict",
        "commit_sha": f"sha{pipeline_id}",
        "pipeline_url": f"http://gitlab.local:8929/p/{pipeline_id}",
        "verdict": {
            "profile": "verdict",
            "verdict": verdict,
            "reference": {"kind": "rolling_median", "samples": 3},
            "aggregate": aggregate
            or {"p95_ms": 200.0, "p99_ms": 400.0, "rps": 20.0, "error_rate_pct": 0.0},
            "deltas": deltas if deltas is not None else [delta()],
            "scenarios": scenarios
            if scenarios is not None
            else [{"scenario": "GET /api/v1/projects", "total_requests": 50}],
            "slo_pass_ratio": 1.0,
        },
        "merged_mrs": [],
        "diffstat": {"files": 1, "commits": 1},
    }


def delta(
    *,
    metric: str = "p95_ms",
    change: float = 40.0,
    status: str = "regressed",
    scenario: str = "GET /api/v1/projects",
) -> dict:
    return {
        "scenario": scenario,
        "metric": metric,
        "reference": 100.0,
        "current": 140.0,
        "change_pct": change,
        "status": status,
    }


def state() -> dict:
    return {"processed": [], "events": {}, "slo_streak": {}}


def test_sharp_event_needs_effect_and_samples():
    events = E.evaluate(pack(), state(), NOW)
    assert len(events) == 1
    assert events[0]["detector"] == "sharp_drop"
    assert events[0]["sample_n"] == 50

    small = E.evaluate(pack(deltas=[delta(change=10.0)]), state(), NOW)
    assert small == [], "10% is below the 20% materiality threshold"

    thin = E.evaluate(
        pack(scenarios=[{"scenario": "GET /api/v1/projects", "total_requests": 8}]),
        state(),
        NOW,
    )
    assert thin == [], "n=8 must not produce a p95 event"


def test_sharp_ignores_low_sample_and_insufficient_statuses():
    low = E.evaluate(pack(deltas=[delta(status="low_sample")]), state(), NOW)
    assert low == []
    insufficient = E.evaluate(
        pack(verdict="insufficient_data", deltas=[delta(status="no_reference")]),
        state(),
        NOW,
    )
    assert insufficient == []


def test_slo_event_fires_on_the_second_consecutive_run():
    first = state()
    assert E.evaluate(pack(deltas=[], aggregate={"p95_ms": 1200.0}), first, NOW) == []
    assert first["slo_streak"]["verdict"]["p95_ms"] == 1

    second = E.evaluate(pack(pipeline_id=701, deltas=[], aggregate={"p95_ms": 1200.0}), first, NOW)
    assert [e["detector"] for e in second] == ["slo_streak"]
    assert second[0]["metric"] == "p95_ms"
    assert second[0]["scope"] == "aggregate"


def test_slo_streak_resets_inside_budget():
    state_ = state()
    E.evaluate(pack(deltas=[], aggregate={"p95_ms": 1200.0}), state_, NOW)
    E.evaluate(pack(pipeline_id=701, deltas=[], aggregate={"p95_ms": 900.0}), state_, NOW)
    assert state_["slo_streak"]["verdict"]["p95_ms"] == 0


def test_cooldown_suppresses_the_same_fingerprint():
    state_ = state()
    events = E.evaluate(pack(), state_, NOW)
    E.record_run(state_, pack())
    E.mark_reported(state_, events, NOW)

    again = E.evaluate(pack(pipeline_id=701), state_, NOW)
    assert again == [], "same fingerprint within 5 runs is suppressed"

    for pid in range(702, 707):
        E.record_run(state_, pack(pipeline_id=pid))
    later = E.evaluate(pack(pipeline_id=707), state_, NOW + timedelta(hours=25))
    assert [e["detector"] for e in later] == ["sharp_drop"], "after cooldown it reports again"


def test_event_pack_is_bounded_and_carries_context():
    many = [delta(scenario=f"GET /api/v1/r{i}") for i in range(30)]
    many_scenarios = [{"scenario": f"GET /api/v1/r{i}", "total_requests": 50} for i in range(30)]
    event_pack = pack(deltas=many, scenarios=many_scenarios)
    built = E.build_pack(event_pack, E.evaluate(event_pack, state(), NOW))
    assert built["schema"] == E.EVENT_PACK_SCHEMA
    assert len(built["deltas"]) == 10
    assert built["events"]
    assert built["verdict"]["aggregate"]
    assert built["cooldown"]["runs"] == 5


def test_caption_mentions_pipeline_and_first_event():
    events = E.evaluate(pack(), state(), NOW)
    caption = E.build_caption(E.build_pack(pack(), events))
    assert "pipeline #700" in caption
    assert "sharp_drop" in caption
    assert len(caption) <= 1024
