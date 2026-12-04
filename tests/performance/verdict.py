"""Perf verdict engine — deterministic assessment of one perf run (SPEC-0035).

Consumes the newest Locust run group (1..N repeats), a bounded history of
previous runs and an optional committed baseline, and produces:

- ``perf-verdict.json`` — schema ``upcp-perf-verdict/v1``
- ``perf-verdict.md``   — human-readable, advisory
- ``perf-history.json`` — schema ``upcp-perf-history/v1``, carry-forward (≤5
  entries per profile)
- a Prometheus text exposition body (``upcp_perf_*``) when a push URL is given

Exit codes: 0 = artifacts written (any verdict); 2 = malformed/missing input
or internal error, no artifacts written.

Usage:
    python tests/performance/verdict.py --results tests/performance/results \
        --profile verdict --history-in perf-history.prev.json \
        --history-out perf-history.json --out-dir . \
        --commit-sha "$CI_COMMIT_SHA" --pipeline-id "$CI_PIPELINE_ID"
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.performance.analyzer import ScenarioResult, parse_locust_csv  # noqa: E402

SCHEMA = "upcp-perf-verdict/v1"
HISTORY_SCHEMA = "upcp-perf-history/v1"
HISTORY_LIMIT = 5
# Deltas carry every regressed/improved entry plus a bounded tail of unchanged
# ones; the full run stays in `scenarios` (TASK-0225).
UNCHANGED_LIMIT = 20

DEFAULT_THRESHOLDS = {
    "p95_pct": 20.0,
    "p99_pct": 20.0,
    "rps_pct": 15.0,
    "error_pct": 50.0,
    "noise_mad_multiplier": 2.0,
}
SLO_TARGETS = {"p95_ms": 1000.0, "p99_ms": 2000.0, "error_rate_pct": 1.0}
# (metric, threshold key, direction) — "up" is worse when it grows
METRIC_RULES = (
    ("p95_ms", "p95_pct", "up"),
    ("p99_ms", "p99_pct", "up"),
    ("rps", "rps_pct", "down"),
    ("error_rate_pct", "error_pct", "up"),
)
REPEAT_RE = re.compile(r"_r\d+$")


# ── pure helpers ──────────────────────────────────────────────────────


def _median(values: list[float]) -> float:
    return float(statistics.median(values)) if values else 0.0


def _mad(values: list[float]) -> float:
    """Median absolute deviation (deterministic noise estimate)."""
    if not values:
        return 0.0
    med = statistics.median(values)
    return float(statistics.median(abs(v - med) for v in values))


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _lbl(value: object) -> str:
    """Escape a Prometheus label value."""
    text = str(value)
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def aggregate_repeats(runs: list[list[ScenarioResult]]) -> list[ScenarioResult]:
    """Median per scenario/metric across repeats; request counts are summed."""
    by_name: dict[str, list[ScenarioResult]] = {}
    order: list[str] = []
    for run in runs:
        for row in run:
            if not row.name:
                continue
            if row.name not in by_name:
                by_name[row.name] = []
                order.append(row.name)
            by_name[row.name].append(row)

    merged: list[ScenarioResult] = []
    for name in order:
        rows = by_name[name]
        total = sum(r.total_requests for r in rows)
        failed = sum(r.failed_requests for r in rows)
        merged.append(
            ScenarioResult(
                name=name,
                total_requests=total,
                failed_requests=failed,
                median_ms=_median([r.median_ms for r in rows]),
                avg_ms=_median([r.avg_ms for r in rows]),
                p95_ms=_median([r.p95_ms for r in rows]),
                p99_ms=_median([r.p99_ms for r in rows]),
                min_ms=min((r.min_ms for r in rows), default=0.0),
                max_ms=max((r.max_ms for r in rows), default=0.0),
                rps=_median([r.rps for r in rows]),
                error_rate_pct=round(failed / total * 100, 2) if total else 0.0,
            )
        )
    return merged


def _rows(results: list[ScenarioResult]) -> dict[str, dict[str, float]]:
    return {
        r.name: {
            "p50_ms": r.median_ms,
            "p95_ms": r.p95_ms,
            "p99_ms": r.p99_ms,
            "rps": r.rps,
            "error_rate_pct": r.error_rate_pct,
            "total_requests": r.total_requests,
        }
        for r in results
        if r.name
    }


def build_history_entry(
    results: list[ScenarioResult], *, profile: str, meta: dict, timestamp: str | None = None
) -> dict:
    return {
        "profile": profile,
        "timestamp": timestamp or _now(),
        "commit_sha": meta.get("commit_sha", ""),
        "pipeline_id": meta.get("pipeline_id"),
        "results": _rows(results),
    }


def append_history(history: dict | None, entry: dict, limit: int = HISTORY_LIMIT) -> dict:
    entries = list((history or {}).get("entries") or [])
    entries.append(entry)
    kept: list[dict] = []
    for profile in {e.get("profile") or "unknown" for e in entries}:
        tail = [e for e in entries if (e.get("profile") or "unknown") == profile][-limit:]
        kept.extend(tail)
    kept.sort(key=lambda e: str(e.get("timestamp") or ""))
    return {"schema": HISTORY_SCHEMA, "limit": limit, "entries": kept}


def _aggregate_view(results: list[ScenarioResult]) -> dict:
    rows = {r.name: r for r in results if r.name}
    if "Aggregated" in rows:
        row = rows["Aggregated"]
        return {
            "p95_ms": row.p95_ms,
            "p99_ms": row.p99_ms,
            "rps": row.rps,
            "error_rate_pct": row.error_rate_pct,
        }
    total = sum(r.total_requests for r in rows.values()) or 1
    return {
        metric: sum(getattr(r, metric) * r.total_requests for r in rows.values()) / total
        for metric in ("p95_ms", "p99_ms", "rps", "error_rate_pct")
    }


def _slo_pass_ratio(results: list[ScenarioResult]) -> float:
    checks = [
        all(getattr(r, metric) <= target for metric, target in SLO_TARGETS.items())
        for r in results
        if r.name and r.name != "Aggregated"
    ]
    return round(sum(1 for ok in checks if ok) / len(checks), 4) if checks else 1.0


def _reference_values(history_entries: list[dict], scenario: str, metric: str) -> list[float]:
    values = []
    for entry in history_entries:
        row = (entry.get("results") or {}).get(scenario)
        if row and row.get(metric) is not None:
            values.append(float(row[metric]))
    return values


def _baseline_rows(baseline: dict | None) -> dict[str, dict]:
    if not baseline:
        return {}
    return {r.get("name"): r for r in baseline.get("results") or [] if r.get("name")}


def compute_verdict(
    current: list[ScenarioResult],
    history: dict | None,
    thresholds: dict,
    *,
    profile: str,
    meta: dict,
    baseline: dict | None = None,
) -> dict:
    thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    entries = [e for e in (history or {}).get("entries") or [] if e.get("profile") == profile]
    base = _baseline_rows(baseline)

    deltas: list[dict] = []
    kinds: list[str] = []
    samples = 0
    for row in current:
        if not row.name or row.name == "Aggregated":
            continue
        for metric, threshold_key, direction in METRIC_RULES:
            values = _reference_values(entries, row.name, metric)
            kind = ""
            reference: float | None = None
            if values:
                reference = _median(values)
                kind = "rolling_median"
                samples = max(samples, len(values))
            elif base.get(row.name, {}).get(metric) is not None:
                reference = float(base[row.name][metric])
                kind = "baseline"
            if reference is None or reference == 0:
                deltas.append(
                    {
                        "scenario": row.name,
                        "metric": metric,
                        "reference": None,
                        "current": getattr(row, metric),
                        "change_pct": None,
                        "status": "no_reference",
                    }
                )
                continue

            kinds.append(kind)
            current_value = float(getattr(row, metric))
            change_pct = (current_value - reference) / reference * 100
            rel_mad = (_mad(values) / reference * 100) if values else 0.0
            guard = max(
                float(thresholds.get(threshold_key, 20.0)),
                float(thresholds.get("noise_mad_multiplier", 2.0)) * rel_mad,
            )
            worse = change_pct > guard if direction == "up" else change_pct < -guard
            better = change_pct < -guard if direction == "up" else change_pct > guard
            status = "regressed" if worse else ("improved" if better else "unchanged")
            deltas.append(
                {
                    "scenario": row.name,
                    "metric": metric,
                    "reference": round(reference, 2),
                    "current": round(current_value, 2),
                    "change_pct": round(change_pct, 2),
                    "status": status,
                }
            )

    regressions = [d for d in deltas if d["status"] == "regressed"]
    improvements = [d for d in deltas if d["status"] == "improved"]
    unchanged = [d for d in deltas if d["status"] == "unchanged"]
    no_reference = [d for d in deltas if d["status"] == "no_reference"]
    kept_unchanged = sorted(unchanged, key=lambda d: abs(d.get("change_pct") or 0.0), reverse=True)[
        :UNCHANGED_LIMIT
    ]
    visible = regressions + improvements + kept_unchanged
    summary = {
        "scenarios": len({r.name for r in current if r.name and r.name != "Aggregated"}),
        "deltas_total": len(deltas),
        "regressed": len(regressions),
        "improved": len(improvements),
        "unchanged": len(unchanged),
        "no_reference": len(no_reference),
        "truncated": len(visible) < len(deltas),
    }
    scenarios = [
        {"scenario": name, **metrics}
        for name, metrics in _rows(current).items()
        if name != "Aggregated"
    ]
    if regressions:
        verdict = "regressed"
    elif improvements:
        verdict = "improved"
    elif not kinds:
        verdict = "insufficient_data"
    else:
        verdict = "neutral"

    reference_kind = kinds[0] if kinds else "none"
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "profile": profile,
        "verdict": verdict,
        "reference": {"kind": reference_kind, "samples": samples},
        "meta": dict(meta),
        "aggregate": {k: round(float(v), 2) for k, v in _aggregate_view(current).items()},
        "summary": summary,
        "scenarios": scenarios,
        "deltas": visible,
        "regressions": regressions,
        "improvements": improvements,
        "slo_pass_ratio": _slo_pass_ratio(current),
        "thresholds": thresholds,
        "history": {"available": bool(entries), "entries_used": len(entries)},
        "gate_policy": "advisory",
    }


def render_markdown(verdict: dict) -> str:
    meta = verdict.get("meta") or {}
    lines = [
        f"# Performance verdict — {verdict.get('profile')}",
        "",
        f"**Verdict:** `{verdict.get('verdict')}` (advisory, does not gate)",
        f"**Reference:** {verdict['reference']['kind']} "
        f"({verdict['reference']['samples']} samples)",
        f"**Pipeline:** {meta.get('pipeline_url') or meta.get('pipeline_id')} "
        f"@ `{str(meta.get('commit_sha') or '')[:12]}`",
        "",
        "| Scenario | Metric | Reference | Current | Δ% | Status |",
        "|----------|--------|-----------|---------|----|--------|",
    ]
    for d in verdict.get("deltas", []):
        change = "—" if d["change_pct"] is None else f"{d['change_pct']:+.1f}"
        lines.append(
            f"| {d['scenario']} | {d['metric']} | {d['reference']} | "
            f"{d['current']} | {change} | {d['status']} |"
        )
    if not verdict.get("deltas"):
        lines.append("| — | — | — | — | — | no data |")
    summary = verdict.get("summary") or {}
    hidden_unchanged = max(0, int(summary.get("unchanged") or 0) - UNCHANGED_LIMIT)
    hidden_noref = int(summary.get("no_reference") or 0)
    if summary.get("truncated") or hidden_noref:
        lines.append("")
        lines.append(
            f"_{hidden_unchanged} unchanged and {hidden_noref} without reference "
            "not shown; full metrics in perf-history.json_"
        )
    lines += [
        "",
        f"SLO pass ratio: {verdict.get('slo_pass_ratio')}",
        "",
        "_Numbers come from Locust results; the verdict is advisory until the "
        "noise calibration decision (SPEC-0035 §9)._",
        "",
    ]
    return "\n".join(lines)


def build_push_body(verdict: dict) -> str:
    profile = _lbl(verdict.get("profile", "unknown"))
    meta = verdict.get("meta") or {}
    score = {"improved": 1, "regressed": -1}.get(verdict.get("verdict"), 0)
    lines = [
        "# TYPE upcp_perf_verdict gauge",
        f'upcp_perf_verdict{{profile="{profile}"}} {score}',
        "# TYPE upcp_perf_slo_pass_ratio gauge",
        f'upcp_perf_slo_pass_ratio{{profile="{profile}"}} '
        f"{float(verdict.get('slo_pass_ratio') or 0):g}",
    ]
    seen: set[tuple[str, str]] = set()
    emitted: set[str] = set()
    # Declare every scenario-level family even when the sample has no deltas:
    # the dashboard contract maps metric names, not observed samples.
    for name in (
        "upcp_perf_p95_ms",
        "upcp_perf_p99_ms",
        "upcp_perf_rps",
        "upcp_perf_error_rate_pct",
    ):
        lines.append(f"# TYPE {name} gauge")
        emitted.add(name)
    scenarios = verdict.get("scenarios") or []
    if scenarios:
        # Full current run: the dashboard keeps every series even when the
        # delta list was capped (TASK-0225).
        for item in scenarios:
            scenario = item.get("scenario")
            if not scenario:
                continue
            for metric in ("p95_ms", "p99_ms", "rps", "error_rate_pct"):
                value = item.get(metric)
                if value is None:
                    continue
                name = f"upcp_perf_{metric}"
                lines.append(
                    f'{name}{{profile="{profile}",scenario="{_lbl(scenario)}"}} {float(value):g}'
                )
    else:
        for d in verdict.get("deltas", []):
            key = (d["scenario"], d["metric"])
            if key in seen or d["current"] is None:
                continue
            seen.add(key)
            name = f"upcp_perf_{d['metric']}"
            if name not in emitted:
                lines.append(f"# TYPE {name} gauge")
                emitted.add(name)
            lines.append(
                f'{name}{{profile="{profile}",scenario="{_lbl(d["scenario"])}"}} '
                f"{float(d['current']):g}"
            )
    agg = verdict.get("aggregate") or {}
    lines += [
        "# TYPE upcp_perf_requests_total gauge",
        f'upcp_perf_requests_total{{profile="{profile}"}} {int(agg.get("total_requests") or 0)}',
        "# TYPE upcp_perf_run_info gauge",
        f'upcp_perf_run_info{{profile="{profile}",'
        f'commit_sha="{_lbl(str(meta.get("commit_sha") or ""))}",'
        f'pipeline_id="{_lbl(meta.get("pipeline_id") or "")}"}} 1',
        "# TYPE upcp_perf_timestamp_seconds gauge",
        f'upcp_perf_timestamp_seconds{{profile="{profile}"}} {int(datetime.now(UTC).timestamp())}',
    ]
    return "\n".join(lines) + "\n"


def push_metrics(verdict: dict, url: str | None) -> None:
    """Best-effort push; observability never changes the job outcome."""
    if not url:
        return
    target = f"{url.rstrip('/')}/metrics/job/upcp_perf/profile/{verdict.get('profile')}"
    try:
        request = urllib.request.Request(
            target, data=build_push_body(verdict).encode("utf-8"), method="PUT"
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            response.read()
        print(f"event=perf_push published profile={verdict.get('profile')}")
    except (OSError, ValueError) as exc:
        print(
            f"event=perf_push skipped profile={verdict.get('profile')} reason={exc}",
            file=sys.stderr,
        )


# ── CLI ───────────────────────────────────────────────────────────────


def _load_json(path: str | None) -> dict | None:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    return json.loads(p.read_text())


def _load_thresholds() -> dict:
    config = Path(__file__).parent / "config" / "sli_slo.yaml"
    try:
        import yaml

        regression = (yaml.safe_load(config.read_text()) or {}).get("regression") or {}
    except (OSError, ImportError, ValueError):
        regression = {}
    return {
        "p95_pct": float(regression.get("latency_increase_pct", 20)),
        "p99_pct": float(regression.get("latency_increase_pct", 20)),
        "rps_pct": float(regression.get("throughput_drop_pct", 15)),
        "error_pct": float(regression.get("error_rate_increase_pct", 50)),
        "noise_mad_multiplier": 2.0,
    }


def _run_group(results_dir: Path) -> list[Path]:
    """Newest run group: repeats of the same profile/scenario/timestamp."""
    candidates = sorted(results_dir.glob("*_stats.csv"), key=lambda p: p.stat().st_mtime)
    if not candidates:
        return []
    newest = candidates[-1]
    key = REPEAT_RE.sub("", newest.stem.replace("_stats", ""))
    return [p for p in candidates if REPEAT_RE.sub("", p.stem.replace("_stats", "")) == key]


def _numeric(value: object) -> object:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UPCP perf verdict engine (SPEC-0035)")
    parser.add_argument("--results", default=str(Path(__file__).parent / "results"))
    parser.add_argument("--profile", default="verdict")
    parser.add_argument("--history-in")
    parser.add_argument("--history-out")
    parser.add_argument(
        "--baseline", default=str(Path(__file__).parent / "results" / "baseline.json")
    )
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--commit-sha", default="")
    parser.add_argument("--pipeline-id", default="")
    parser.add_argument("--pipeline-url", default="")
    parser.add_argument("--push-url", default="")
    parser.add_argument("--history-limit", type=int, default=HISTORY_LIMIT)
    args = parser.parse_args(argv)

    try:
        csvs = _run_group(Path(args.results))
        runs = [parse_locust_csv(str(p)) for p in csvs]
        if not any(runs) or not any(row.name for run in runs for row in run):
            raise ValueError(f"no usable Locust rows under {args.results}")
        current = aggregate_repeats(runs)
        history = _load_json(args.history_in)
        baseline = _load_json(args.baseline)
        meta = {
            "commit_sha": args.commit_sha,
            "pipeline_id": _numeric(args.pipeline_id),
            "pipeline_url": args.pipeline_url,
            "pipeline_source": os.environ.get("CI_PIPELINE_SOURCE", "local"),
        }
        verdict = compute_verdict(
            current,
            history,
            _load_thresholds(),
            profile=args.profile,
            meta=meta,
            baseline=baseline,
        )
    except Exception as exc:  # malformed input must not leave partial artifacts
        print(f"ERROR: perf verdict failed: {exc}", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "perf-verdict.json").write_text(json.dumps(verdict, indent=2) + "\n")
    (out_dir / "perf-verdict.md").write_text(render_markdown(verdict))

    if args.history_out:
        entry = build_history_entry(current, profile=args.profile, meta=meta)
        updated = append_history(history, entry, limit=args.history_limit)
        Path(args.history_out).write_text(json.dumps(updated, indent=2) + "\n")

    push_metrics(verdict, args.push_url or None)
    print(
        f"event=perf_verdict verdict={verdict['verdict']} profile={args.profile} "
        f"pipeline={meta['pipeline_id']} regressions={len(verdict['regressions'])}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
