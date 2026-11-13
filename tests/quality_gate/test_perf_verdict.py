"""Tests for the perf verdict engine (SPEC-0035 / TASK-0213).

RED PHASE: `tests.performance.verdict` does not exist yet — every test in
this module fails at import until TASK-0213 is implemented. The tests below
are the contract: repeats aggregation, rolling reference, noise guard,
boundary semantics, rendering, push exposition, CLI failure modes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.performance import verdict as V  # noqa: E402
from tests.performance.analyzer import ScenarioResult  # noqa: E402

PERF_HEADER = (
    "Type,Name,Request Count,Failure Count,Median Response Time,"
    "Average Response Time,Min Response Time,Max Response Time,"
    "Average Content Size,Requests/s,Failures/s,50%,66%,75%,80%,90%,95%,"
    "98%,99%,99.9%,99.99%,100%\n"
)
THRESHOLDS = {
    "p95_pct": 20.0,
    "p99_pct": 20.0,
    "rps_pct": 15.0,
    "error_pct": 50.0,
    "noise_mad_multiplier": 2.0,
}
META = {
    "commit_sha": "deadbeef",
    "pipeline_id": 510,
    "pipeline_url": "http://gitlab.local:8929/dmitry.kovalchuk/upcp/-/pipelines/510",
    "pipeline_source": "push",
}


def row(name: str, p95: float, *, rps: float = 10.0, p99: float | None = None,
        req: int = 100, fail: int = 0) -> ScenarioResult:
    return ScenarioResult(
        name=name,
        total_requests=req,
        failed_requests=fail,
        median_ms=p95 / 2,
        avg_ms=p95 / 2,
        p95_ms=p95,
        p99_ms=p99 if p99 is not None else p95 * 1.2,
        rps=rps,
        error_rate_pct=(fail / req * 100) if req else 0.0,
    )


def history(profile: str, samples: list[float],
            scenario: str = "GET /api/v1/projects") -> dict:
    entries = []
    for i, sample in enumerate(samples):
        entries.append(
            {
                "profile": profile,
                "timestamp": f"2026-11-{10 + i:02d}T03:00:00",
                "commit_sha": f"sha{i}",
                "pipeline_id": 500 + i,
                "results": {
                    scenario: {
                        "p50_ms": sample / 2,
                        "p95_ms": sample,
                        "p99_ms": sample * 1.2,
                        "rps": 10.0,
                        "error_rate_pct": 0.0,
                        "total_requests": 100,
                    }
                },
            }
        )
    return {"schema": "upcp-perf-history/v1", "limit": 5, "entries": entries}


def write_run(results_dir: Path, name: str, rows: list[ScenarioResult]) -> Path:
    path = results_dir / name
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(
        f"GET,{r.name},{r.total_requests},{r.failed_requests},{r.median_ms},"
        f"{r.avg_ms},{r.median_ms},{r.p99_ms},100,{r.rps},0.0,"
        f"{r.median_ms},{r.median_ms},{r.median_ms},{r.median_ms},"
        f"{r.median_ms},{r.p95_ms},{r.p99_ms},{r.p99_ms},{r.p99_ms},"
        f"{r.p99_ms},{r.p99_ms}\n"
        for r in rows
    )
    path.write_text(PERF_HEADER + body)
    return path


# ── repeats aggregation ────────────────────────────────────────────────


def test_median_across_repeats():
    runs = [
        [row("GET /a", 100.0, req=10), row("GET /b", 300.0, req=10)],
        [row("GET /a", 300.0, req=10), row("GET /b", 100.0, req=10)],
        [row("GET /a", 200.0, req=10), row("GET /b", 500.0, req=10)],
    ]
    merged = {r.name: r for r in V.aggregate_repeats(runs)}
    assert merged["GET /a"].p95_ms == pytest.approx(200.0)
    assert merged["GET /b"].p95_ms == pytest.approx(300.0)
    assert merged["GET /a"].total_requests == 30


def test_aggregate_repeats_single_run_is_identity():
    merged = V.aggregate_repeats([[row("GET /a", 123.0)]])
    assert merged[0].p95_ms == pytest.approx(123.0)


# ── reference selection ────────────────────────────────────────────────


def test_rolling_reference_uses_median_of_history():
    current = [row("GET /api/v1/projects", 210.0)]
    out = V.compute_verdict(
        current, history("verdict", [100.0, 200.0, 400.0]),
        THRESHOLDS, profile="verdict", meta=META,
    )
    assert out["reference"]["kind"] == "rolling_median"
    assert out["reference"]["samples"] == 3
    delta = out["deltas"][0]
    assert delta["reference"] == pytest.approx(200.0)
    assert delta["change_pct"] == pytest.approx(5.0, abs=0.5)


def test_baseline_fallback_when_history_missing():
    baseline = {"results": [{"name": "GET /api/v1/projects", "p95_ms": 100.0,
                             "p99_ms": 120.0, "rps": 10.0, "error_rate_pct": 0.0}]}
    out = V.compute_verdict(
        [row("GET /api/v1/projects", 110.0)], {"schema": "upcp-perf-history/v1", "entries": []},
        THRESHOLDS, profile="verdict", meta=META, baseline=baseline,
    )
    assert out["reference"]["kind"] == "baseline"
    assert out["verdict"] in {"neutral", "improved", "regressed"}


def test_insufficient_data_without_history_or_baseline():
    out = V.compute_verdict(
        [row("GET /api/v1/projects", 100.0)],
        {"schema": "upcp-perf-history/v1", "entries": []},
        THRESHOLDS, profile="verdict", meta=META,
    )
    assert out["verdict"] == "insufficient_data"
    assert out["reference"]["kind"] == "none"


# ── noise guard and boundaries ─────────────────────────────────────────


def test_noise_guard_keeps_status_unchanged():
    # history [100, 300, 500]: median 300, MAD 200 → 2*MAD/median ≈ 133%
    out = V.compute_verdict(
        [row("GET /api/v1/projects", 400.0)], history("verdict", [100.0, 300.0, 500.0]),
        THRESHOLDS, profile="verdict", meta=META,
    )
    delta = out["deltas"][0]
    assert delta["status"] == "unchanged"
    assert out["verdict"] in {"neutral", "insufficient_data"}


def test_threshold_boundary_is_unchanged():
    out = V.compute_verdict(
        [row("GET /api/v1/projects", 120.0)], history("verdict", [100.0]),
        THRESHOLDS, profile="verdict", meta=META,
    )
    assert out["deltas"][0]["change_pct"] == pytest.approx(20.0, abs=0.01)
    assert out["deltas"][0]["status"] == "unchanged"


def test_regression_detected_beyond_noise():
    out = V.compute_verdict(
        [row("GET /api/v1/projects", 150.0)], history("verdict", [100.0, 100.0, 100.0]),
        THRESHOLDS, profile="verdict", meta=META,
    )
    assert out["deltas"][0]["status"] == "regressed"
    assert out["verdict"] == "regressed"
    assert out["deltas"][0]["scenario"] == "GET /api/v1/projects"


def test_improvement_detected_beyond_noise():
    out = V.compute_verdict(
        [row("GET /api/v1/projects", 50.0, rps=12.0)],
        history("verdict", [100.0, 100.0, 100.0]), THRESHOLDS,
        profile="verdict", meta=META,
    )
    assert out["deltas"][0]["status"] == "improved"
    assert out["verdict"] == "improved"


def test_profile_isolation_history_is_per_profile():
    out = V.compute_verdict(
        [row("GET /api/v1/projects", 150.0)], history("load", [100.0, 100.0, 100.0]),
        THRESHOLDS, profile="verdict", meta=META,
    )
    assert out["reference"]["kind"] == "none"
    assert out["verdict"] == "insufficient_data"


# ── history carry-forward ──────────────────────────────────────────────


def test_append_history_caps_window_and_isolates_profiles():
    hist = history("verdict", [100.0, 110.0, 120.0, 130.0, 140.0])
    entry = {"profile": "load", "timestamp": "2026-11-13T03:00:00",
             "commit_sha": "x", "pipeline_id": 900,
             "results": {"GET /a": {"p95_ms": 1.0}}}
    out = V.append_history(hist, entry, limit=5)
    verdict_entries = [e for e in out["entries"] if e["profile"] == "verdict"]
    load_entries = [e for e in out["entries"] if e["profile"] == "load"]
    assert len(verdict_entries) == 5
    assert len(load_entries) == 1
    assert out["schema"] == "upcp-perf-history/v1"


# ── rendering and exposition ───────────────────────────────────────────


def test_markdown_render_contains_verdict_and_deltas():
    out = V.compute_verdict(
        [row("GET /api/v1/projects", 150.0)], history("verdict", [100.0, 100.0, 100.0]),
        THRESHOLDS, profile="verdict", meta=META,
    )
    md = V.render_markdown(out)
    assert "regressed" in md.lower()
    assert "GET /api/v1/projects" in md
    assert "advisory" in md.lower()


def test_push_body_escapes_label_values():
    out = V.compute_verdict(
        [row('GET /weird"path\\with\nnewline', 150.0)],
        history("verdict", [100.0, 100.0, 100.0], scenario='GET /weird"path\\with\nnewline'),
        THRESHOLDS, profile="verdict", meta=META,
    )
    body = V.build_push_body(out)
    assert "upcp_perf_verdict{profile=\"verdict\"}" in body
    assert "upcp_perf_p95_ms{" in body
    assert '\\"' in body  # quote escaped
    assert "\\n" not in body.split("scenario=")[0]  # no raw newline inside a label


# ── CLI failure modes ──────────────────────────────────────────────────


def test_malformed_csv_exit2_no_artifacts(tmp_path: Path):
    results = tmp_path / "results"
    results.mkdir()
    (results / "verdict_scenario_mixed_x_stats.csv").write_text("garbage,not,locust\n")
    out_dir = tmp_path / "out"
    rc = V.main([
        "--results", str(results),
        "--profile", "verdict",
        "--history-out", str(tmp_path / "perf-history.json"),
        "--out-dir", str(out_dir),
        "--commit-sha", "deadbeef",
        "--pipeline-id", "510",
    ])
    assert rc == 2
    assert not (out_dir / "perf-verdict.json").exists()


def test_cli_writes_verdict_and_history_on_valid_input(tmp_path: Path):
    results = tmp_path / "results"
    write_run(results, "verdict_scenario_mixed_20261113_stats.csv",
              [row("GET /a", 150.0)])
    hist_path = tmp_path / "perf-history-in.json"
    hist_path.write_text(json.dumps(history("verdict", [100.0, 100.0, 100.0],
                                            scenario="GET /a")))
    out_dir = tmp_path / "out"
    rc = V.main([
        "--results", str(results),
        "--profile", "verdict",
        "--history-in", str(hist_path),
        "--history-out", str(tmp_path / "perf-history.json"),
        "--out-dir", str(out_dir),
        "--commit-sha", "deadbeef",
        "--pipeline-id", "510",
    ])
    assert rc == 0
    artifact = json.loads((out_dir / "perf-verdict.json").read_text())
    assert artifact["schema"] == "upcp-perf-verdict/v1"
    assert artifact["gate_policy"] == "advisory"
    assert artifact["meta"]["commit_sha"] == "deadbeef"
    assert (out_dir / "perf-verdict.md").exists()
    history_out = json.loads((tmp_path / "perf-history.json").read_text())
    assert any(e["commit_sha"] == "deadbeef" for e in history_out["entries"])


def test_verdict_profile_has_repeats():
    import yaml

    profiles = yaml.safe_load(
        (REPO_ROOT / "tests/performance/config/profiles.yaml").read_text()
    )["profiles"]
    assert "verdict" in profiles
    assert profiles["verdict"]["repeats"] == 3
    assert profiles["verdict"]["scenarios"] == ["scenario_mixed"]
