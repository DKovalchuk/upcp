"""Deterministic perf events and the bounded report pack (TASK-0305).

A report exists only when this module says so. No model, no heuristics:

- T1 ``sharp_drop`` — a regressed delta above θ *and* above the sample gate;
- T3 ``slo_streak`` — the same SLO broken on two consecutive processed runs;
- T2 (trend/CUSUM) arrives with the analysis ledger and is not implemented here.

Every event carries a fingerprint; the same fingerprint is suppressed for
``COOLDOWN_RUNS`` runs or 24 hours, whichever is later.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

EVENT_PACK_SCHEMA = "upcp-perf-event-pack/v1"
COOLDOWN_RUNS = 5
COOLDOWN = timedelta(hours=24)
DELTA_ROWS = 10

# Positive θ = growth is bad; rps is inverted (a drop is bad).
EFFECT_PCT = {"p95_ms": 20.0, "p99_ms": 20.0, "rps": -15.0}
SAMPLE_GATES = {"p95_ms": 30, "p99_ms": 100}
SLO_TARGETS = {"p95_ms": 1000.0, "p99_ms": 2000.0, "error_rate_pct": 1.0}


def _now(now: datetime | None = None) -> datetime:
    return now or datetime.now(UTC)


def _scenario_samples(pack: dict) -> dict[str, int]:
    verdict = pack.get("verdict") or {}
    return {
        str(row.get("scenario")): int(row.get("total_requests") or 0)
        for row in verdict.get("scenarios") or []
        if row.get("scenario")
    }


def _fingerprint(profile: str, scope: str, metric: str, detector: str) -> str:
    return f"{profile}|{scope}|{metric}|regressed|{detector}"


def _cooled(state: dict, fingerprint: str, now: datetime) -> bool:
    record = (state.get("events") or {}).get(fingerprint)
    if not record:
        return False
    run_index = int(record.get("run_index") or 0)
    current = len(state.get("processed") or [])
    if current - run_index < COOLDOWN_RUNS:
        return True
    try:
        reported = datetime.fromisoformat(record.get("reported_at", ""))
    except ValueError:
        return False
    if reported.tzinfo is None:
        reported = reported.replace(tzinfo=UTC)
    return now - reported < COOLDOWN


def _event(
    *,
    detector: str,
    profile: str,
    scope: str,
    metric: str,
    current: float,
    threshold: float,
    change_pct: float | None,
    pipeline_id: int,
    sample_n: int | None = None,
) -> dict:
    return {
        "detector": detector,
        "severity": "S1" if detector == "sharp_drop" else "S3",
        "profile": profile,
        "scope": scope,
        "metric": metric,
        "current": current,
        "threshold": threshold,
        "change_pct": change_pct,
        "sample_n": sample_n,
        "pipeline_id": pipeline_id,
        "fingerprint": _fingerprint(profile, scope, metric, detector),
    }


def sharp_events(pack: dict, state: dict, now: datetime | None = None) -> list[dict]:
    """T1: a material, well-sampled regression in this run."""
    now = _now(now)
    verdict = pack.get("verdict") or {}
    samples = _scenario_samples(pack)
    profile = str(pack.get("profile") or "verdict")
    pipeline_id = int(pack.get("pipeline_id") or 0)
    events: list[dict] = []
    for delta in verdict.get("deltas") or []:
        metric = delta.get("metric")
        if delta.get("status") != "regressed" or metric not in EFFECT_PCT:
            continue
        change = delta.get("change_pct")
        if change is None:
            continue
        threshold = EFFECT_PCT[metric]
        material = change <= threshold if metric == "rps" else change >= threshold
        if not material:
            continue
        sample_n = samples.get(str(delta.get("scenario")), 0)
        if sample_n < SAMPLE_GATES.get(metric, 0):
            continue
        fingerprint = _fingerprint(profile, str(delta.get("scenario")), str(metric), "sharp_drop")
        if _cooled(state, fingerprint, now):
            continue
        events.append(
            _event(
                detector="sharp_drop",
                profile=profile,
                scope=str(delta.get("scenario")),
                metric=str(metric),
                current=float(delta.get("current") or 0.0),
                threshold=float(delta.get("reference") or 0.0),
                change_pct=float(change),
                pipeline_id=pipeline_id,
                sample_n=sample_n,
            )
        )
    return events


def slo_events(pack: dict, state: dict, now: datetime | None = None) -> list[dict]:
    """T3: the same SLO breached on two consecutive processed runs."""
    now = _now(now)
    verdict = pack.get("verdict") or {}
    aggregate = verdict.get("aggregate") or {}
    profile = str(pack.get("profile") or "verdict")
    pipeline_id = int(pack.get("pipeline_id") or 0)
    streaks = state.setdefault("slo_streak", {}).setdefault(profile, {})
    if state.get("slo_last_pipeline") == pipeline_id:
        return []  # re-evaluation of the same pending pipeline
    events: list[dict] = []
    for metric, target in SLO_TARGETS.items():
        current = float(aggregate.get(metric) or 0.0)
        breached = current > target
        if not breached:
            streaks[metric] = 0
            continue
        streaks[metric] = int(streaks.get(metric) or 0) + 1
        if streaks[metric] < 2:
            continue
        fingerprint = _fingerprint(profile, "aggregate", metric, "slo_streak")
        if _cooled(state, fingerprint, now):
            continue
        events.append(
            _event(
                detector="slo_streak",
                profile=profile,
                scope="aggregate",
                metric=metric,
                current=current,
                threshold=target,
                change_pct=None,
                pipeline_id=pipeline_id,
            )
        )
    state["slo_last_pipeline"] = pipeline_id
    return events


def evaluate(pack: dict, state: dict, now: datetime | None = None) -> list[dict]:
    return sharp_events(pack, state, now) + slo_events(pack, state, now)


def record_run(state: dict, pack: dict) -> None:
    """Advance the cursor and baseline for a pipeline without an event."""
    pipeline_id = int(pack.get("pipeline_id") or 0)
    processed = state.setdefault("processed", [])
    if pipeline_id not in processed:
        processed.append(pipeline_id)
    state["last_pipeline_id"] = max(int(state.get("last_pipeline_id") or 0), pipeline_id)
    if pack.get("commit_sha"):
        state["last_commit_sha"] = pack["commit_sha"]
    verdict = pack.get("verdict") or {}
    state["regression_profile"] = pack.get("profile")
    state["regression_keys"] = [
        f"{delta.get('scenario')}|{delta.get('metric')}"
        for delta in verdict.get("deltas") or []
        if delta.get("status") == "regressed"
    ]


def mark_reported(state: dict, events: list[dict], now: datetime | None = None) -> None:
    now = _now(now)
    run_index = len(state.get("processed") or [])
    for event in events:
        state.setdefault("events", {})[event["fingerprint"]] = {
            "pipeline_id": event["pipeline_id"],
            "run_index": run_index,
            "reported_at": now.isoformat(),
            "detector": event["detector"],
        }


def build_pack(pack: dict, events: list[dict]) -> dict:
    """The only input the model sees: bounded, numbers already computed."""
    verdict = pack.get("verdict") or {}
    deltas = sorted(
        verdict.get("deltas") or [],
        key=lambda d: abs(float(d.get("change_pct") or 0.0)),
        reverse=True,
    )[:DELTA_ROWS]
    return {
        "schema": EVENT_PACK_SCHEMA,
        "pipeline_id": pack.get("pipeline_id"),
        "profile": pack.get("profile"),
        "commit_sha": pack.get("commit_sha"),
        "pipeline_url": pack.get("pipeline_url"),
        "verdict": {
            "verdict": verdict.get("verdict"),
            "reference": verdict.get("reference"),
            "aggregate": verdict.get("aggregate"),
            "slo_pass_ratio": verdict.get("slo_pass_ratio"),
        },
        "events": events,
        "deltas": deltas,
        "merged_mrs": pack.get("merged_mrs") or [],
        "diffstat": pack.get("diffstat") or {},
        "cooldown": {"runs": COOLDOWN_RUNS, "hours": int(COOLDOWN.total_seconds() // 3600)},
    }


def build_caption(pack: dict) -> str:
    events = pack.get("events") or []
    first = events[0] if events else {}
    pipeline_id = pack.get("pipeline_id")
    scope = first.get("scope", "—")
    metric = first.get("metric", "—")
    change = first.get("change_pct")
    tail = f" · {change:+.1f}%" if isinstance(change, (int, float)) else ""
    return (
        f"Perf · pipeline #{pipeline_id}: событий {len(events)} · "
        f"{first.get('detector', '—')} · {scope} {metric}{tail}"
    )[:1024]


def dumps(pack: dict) -> str:
    return json.dumps(pack, ensure_ascii=False, indent=2) + "\n"
