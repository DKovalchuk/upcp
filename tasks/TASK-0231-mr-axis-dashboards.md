# TASK-0231 — MR-axis trend series and dashboards (Perf Trends + Quality Gate)

**Spec:** `specs/SPEC-0037-quality-gate-hardening.md` (R7, AC10)
**Design:** `design/DESIGN-0037-quality-gate-hardening.md` (§2.2, D10–D12)
**Status:** ready (approved, awaiting implementation)
**Level:** feature (new capability, CI + observability, 6 files)
**Branch:** `feature/TASK-0231-mr-axis-dashboards`
**Created:** 2026-11-14
**Depends on:** TASK-0228 (artifact fields), TASK-0230 (gate gauges)

## Goal

Make periodic measurements comparable **per merge request** instead of per
calendar day: every run becomes one point labelled with its MR IID, dashboards
plot X = MR IID, and the line has no gaps between runs. Opening MR !159 tells
you exactly what that merge did to p95, rps and the verdict.

## Non-goals

- Changing the verdict, thresholds or profiles.
- A new metrics service or datasource plugin (pushgateway + Prometheus only).
- Charting all 747 scenarios (unreadable and heavy) — curated points only.
- Removing the time view (it stays, collapsed).
- Gate alert delivery (TASK-0230 covers the rule only).

## Design

- **Current state (verified 2026-11-14):** `perf:verdict` pushes
  `upcp_perf_*` into one pushgateway group (`job/upcp_perf/profile/<p>`), so
  every run **overwrites** the previous values; Prometheus keeps a 15 s step
  between runs. The dashboard `perf-trends.json` uses `timeseries` +
  `topk(8, …)` on that time axis: plateaus, legend churn and gaps. Merge
  commits reliably carry `See merge request …!N` (checked on 9922826,
  c5ec433, 19edd55), and `CI_COMMIT_MESSAGE` is available in the job.
- **Target data:**
  - `mr_iid_from_message(message, env)` → `int | None`: regex
    `See merge request .*!(\d+)`, fallback `CI_MERGE_REQUEST_IID`, else `None`.
  - `verdict_trend.py`: `build_trend_body(verdict, mr_iid)` → curated points
    (aggregate p95/p99/rps/error_rate + every `regressed`/`improved` scenario
    from `deltas`); `push_trend(body, url, profile, mr)` → `POST
    /metrics/job/upcp_perf_runs/profile/<p>/mr/<iid>`; `evict_window(window,
    mr, limit=20)` → `(new_window, evicted)`; `delete_group(...)`
    best-effort.
  - `perf-history.json` gains `mr_window` (≤20 IIDs). Runs without an MR
    (nightly, direct push) get no trend point — no fake `mr=0`.
  - gate mirror: `gate-history.json` (carry-forward via jobs API) with its own
    `mr_window`; points `upcp_gate_point{profile,suite,metric,mr}`.
  - `upcp_perf_mr_info{mr,pipeline,verdict}` / `upcp_gate_mr_info{mr,pipeline}`
    value 1 for the «Merges» table.
- **Target dashboards:**
  - Row **«Per merge (MR axis)»**, panels `xychart`:
    P95 by merge, P99 by merge, Throughput by merge, Error rate by merge
    (X = `mr`, series = `scenario`, variable `$scenario` multipick);
    verdict by merge (points coloured by `upcp_perf_verdict` per MR).
  - Row **«Raw time view»** (collapsed): the current `timeseries` + verdict
    timeline, unchanged, for incident correlation.
  - Row **«Nightly load»**: time-based p95/rps for `profile="load"`.
  - Row **«Quality Gate»**: `gate red` and `duration` per merge (xychart,
    X = `mr`), RC per suite as a table.
  - Table **«Merges»**: `mr`, pipeline link, verdict, commit (from
    `*_mr_info` + `perf-history` labels).
- **Files/symbols:** new `tests/performance/verdict_trend.py`,
  `tests/quality_gate/mr_axis.py` (shared MR helpers? keep one copy in
  `verdict_trend.py` and import), `tests/quality_gate/gate_metrics.py`
  (trend part), `observability/grafana/dashboards/dev/perf-trends.json`
  (rework), `observability/grafana/dashboards/dev/quality-gate.json` (new),
  `tests/quality_gate/test_grafana_mr_axis.py`.
- **Risks:** dashboards are JSON blobs — pin them with contract tests (panel
  type, x field, datasource variable); pushgateway groups without cleanup grow
  forever — window + DELETE; `topk` is dropped on the MR axis (points, not
  ranking) to stop legend churn; a batch merge points at the **batch MR**
  (member MRs stay in the assessment text).

## Acceptance Criteria

- [ ] **AC1** MR IID parsed from `See merge request …!N`; absent → `None`;
  `CI_MERGE_REQUEST_IID` fallback; merge-of-merge handled.
- [ ] **AC2** `build_trend_body` emits points only for aggregate + regressed/
  improved scenarios, each with `mr` and `pipeline` labels.
- [ ] **AC3** Push goes to `/job/upcp_perf_runs/profile/<p>/mr/<iid>`; a run
  without MR is skipped with `event=perf_trend skipped reason=no_mr`.
- [ ] **AC4** Window: the 21st MR evicts the oldest IID and DELETEs its group
  best-effort; a failed DELETE never fails the job.
- [ ] **AC5** Gate telemetry mirrors AC2–AC4 with `upcp_gate_point` and
  `gate-history.json`.
- [ ] **AC6** Perf dashboard: main panels are `xychart` with `x = mr`, raw row
  collapsed, nightly row present, `${datasource}` used, no pinned UID.
- [ ] **AC7** Quality Gate dashboard: red/duration per merge on the MR axis,
  RC table.
- [ ] **AC8** `tests/quality_gate` green; existing time-series panels remain
  valid JSON.

## Tests (red first)

`tests/quality_gate/test_mr_axis.py`:

- T1 `mr_iid_from_message` — normal merge, no line, batch MR, `!0` ignored.
- T2 trend body: aggregate + 2 regressed + 1 improved ⇒ 4 metrics × points;
  `unchanged`/`no_reference` excluded.
- T3 group path contains `mr/<iid>`; labels `mr`, `pipeline` present.
- T4 no MR ⇒ skipped event, zero HTTP.
- T5 window overflow ⇒ evicted IID + DELETE call; DELETE 500 ⇒ exit 0.
- T6 gate trend body mirrors the contract.

`tests/quality_gate/test_grafana_mr_axis.py`:

- T7 both dashboards: valid JSON, uid stable, main panels `xychart`,
  `x` field `mr`, raw row `collapsed: true`, nightly targets `profile="load"`.
- T8 no pinned datasource UID; `${datasource}` present.

## Verification

```bash
python -m pytest tests/quality_gate -q --no-cov -o pythonpath=
python tests/performance/verdict.py --results tests/performance/results \
  --profile verdict --mr-iid 159 --out-dir /tmp/trend-check --push-url ""
```

Live: after two merges, `upcp_perf_point{mr=~".+"}` has two IIDs; the dashboard
shows two points per scenario, X = MR IID; the raw row still shows the time
step; nightly row shows `profile="load"` only.

## Design gate

Approved: Dmitry 2026-11-14 — "я утверждаю рекомендуемый тобой вариант."
(MR-axis dashboards; window 10–20 MRs → 20)
