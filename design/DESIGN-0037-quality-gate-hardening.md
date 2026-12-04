# DESIGN-0037 — Quality gate hardening

**Spec:** `specs/SPEC-0037-quality-gate-hardening.md`
**Status:** draft (design review pending)
**Created:** 2026-11-14
**Owner:** Dmitry

## 1. Current state

### 1.1 Code map (verified against real files 2026-11-14)

| File | Symbols | Note |
|------|---------|------|
| `tests/performance/verdict.py` (501 lines) | `_reference_values` (190), `compute_verdict` (207), `build_history_entry` (139), `render_markdown` (297), `build_push_body` (328), `push_metrics` (383), `main` (447) | one module does compare + render + push |
| `tests/performance/results/baseline.json` | `timestamp`, `results` | **no** `profile`/`users`/`run_time`; measured 2026-10-24 at 50 users × 5 min |
| `tests/performance/config/profiles.yaml` | `verdict` 20 u × 45 s × 3; `load` 50 u × 5 min; `concurrency` 50 u × 3 min | `concurrency` is referenced only by `all`, never by the gate |
| `.gitlab-ci.yml` | `quality:gate` (474) rules `develop`/`schedule`; `PERF_P=verdict|load` (596); `perf:verdict` (644) advisory | gate is hard (`allow_failure: false`), verdict is not |
| `tests/quality_gate/aggregate.py` | writes `quality-report.json` (`upcp-quality-report/v1`, `suites.performance|chaos|security`, per-suite `status`, `summary`) | source of truth for gate telemetry |
| `observability/prometheus-dev.yml` | `rule_files: alerts.yml`; `upcp-pushgateway` job (`honor_labels`) | rule delivery already wired |
| `observability/grafana/provisioning/dashboards/dev.yaml` + `dashboards/dev/` | dev-only provider, folder `UPCP Dev` | perf dashboard lives here |
| `docker-compose.dev.yml` | pushgateway `UPCP_PORT_PUSHGATEWAY` 39098 | reachable from CI as `pushgateway:9091` |
| `tests/quality_gate/` | 67 tests, incl. 15 alerting | run with `-o pythonpath=` |

### 1.2 Flow in plain language

`quality:gate` builds an ephemeral stack, runs e2e/chaos/security/perf, aggregates
`quality-report.json`, and exits with the max suite RC. `perf:verdict` then reads
the gate's CSV artifacts, compares every scenario metric against a reference,
and writes `perf-verdict.json` + `perf-history.json`; it also pushes
`upcp_perf_*`. The review agent reads the artifact afterwards.

### 1.3 Data and external calls

- `perf-history.json` entries are already per profile (`profile` field).
- Baseline is **not** per profile and is used whenever history is empty.
- `compute_verdict` compares `current` vs reference in **percent** for all four
  metrics; a zero reference cannot be divided → `no_reference`.
- Gate telemetry: none. `quality-report.json` is an artifact only.

### 1.4 Existing tests

`test_perf_verdict.py` (16), `test_perf_metrics_contract.py` (7),
`test_ci_perf_verdict_contract.py` (6), `test_perf_notify.py` (15),
`test_perf_transport.py` (3), `test_aggregate.py` + reporter tests. No test
pins baseline provenance, error-rate semantics, key uniqueness, MR-tier rules,
or gate gauges.

### 1.5 Relevant smells

- `verdict.py` is 501 lines — over the 300-line budget; comparison logic is
  tangled with rendering and push.
- `reference == 0` conflates "no data" with "target is zero".
- Scenario names arrive from Locust in two shapes; nothing normalises them.
- The gate job is the longest job in the pipeline but leaves no trend.

## 2. Target design

### 2.1 Components and responsibilities

| Component | Responsibility |
|-----------|----------------|
| `tests/performance/verdict_compare.py` (new, ~170 lines) | `scenario_key`, `reference_for`, `compare_metric`, `compare_all`; owns provenance, pp rule, dedupe |
| `tests/performance/verdict.py` (~340 lines after extraction) | orchestration, history, markdown, push, CLI |
| `tests/performance/verdict_trend.py` (new, ~90 lines) | `mr_iid_from_message`, `build_trend_body`, `push_trend`, `evict_window`; owns the MR axis data |
| `tests/quality_gate/gate_metrics.py` (new, ~90 lines) | read `quality-report.json` + RCs, emit/push `upcp_gate_*` |
| `.gitlab-ci.yml` `gate:mr` | `extends: quality:gate`, rules on `gate:full` label |
| `observability/grafana/dashboards/dev/perf-trends.json` (rework) | main panels XY chart, X = MR IID; raw time row collapsed; nightly panel |
| `observability/grafana/dashboards/dev/quality-gate.json` | gate RCs/duration on the same MR axis |
| `observability/prometheus/alerts.yml` | `GateRedTwice` rule |

### 2.2 Interfaces and contracts

**Baseline provenance** (`baseline.json`, additive):

```json
{"schema": "upcp-perf-baseline/v2", "profile": "load", "users": 50,
 "run_time": "5m", "timestamp": "2026-10-24T…", "results": [...]}
```

`reference_for(profile, entries, baseline, scenario, metric)` uses:
history of the same profile → else baseline **iff** `baseline.profile == profile`
→ else `None` (⇒ `reference.kind = "none"`, verdict `insufficient_data` when no
delta has a reference).

**Delta shape** (additive, `upcp-perf-verdict/v1`):

```json
{"scenario": "POST /api/v1/projects", "metric": "error_rate_pct",
 "reference": 0.0, "current": 1.5, "change_pct": null, "change_pp": 1.5,
 "status": "regressed"}
```

`error_rate`: `status` from `current > slos.error_rate_pct` (regressed) /
`current < reference - guard_pp` (improved) / else unchanged. `change_pct`
stays `null` for that metric; TASK-0225 keeps its `deltas` cap unchanged.

**Key normalisation:** `/api/v1/x [POST]` → `POST /api/v1/x`; dedupe keeps the
first occurrence after normalisation and records `duplicates` count in the
verdict meta.

**`gate:mr`:** `extends: .quality-gate` (script extracted to a hidden job),
`rules: [{if: '$CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_LABELS =~ /gate:full/',
variables: {QUALITY_PROFILE: "quick"}}]`, `allow_failure: false`,
`needs: []` (the MR pipeline already runs backend jobs; the gate builds its own
stack).

**Gate gauges** (job `upcp_gate`, pushgateway):

```text
upcp_gate_red{profile} 0|1
upcp_gate_duration_seconds{profile}
upcp_gate_rc{profile,suite} 0..N
upcp_gate_suites_ok{profile}
upcp_gate_suites_missing{profile}
upcp_gate_timestamp_seconds{profile}
```

**Alert rule:** `GateRedTwice`: `max_over_time(upcp_gate_red[2h]) == 1 and
count_over_time(upcp_gate_red[2h] >= 1) >= 2` (for: 1m) — visible in Grafana.

**MR-axis trend series** (TASK-0231, `upcp_perf_point` / `upcp_gate_point`):

```text
POST /metrics/job/upcp_perf_runs/profile/<profile>/mr/<iid>
  upcp_perf_point{scenario="…",metric="p95_ms",mr="159"} 180.0
```

- `mr` = IID parsed from `CI_COMMIT_MESSAGE` (`See merge request …!N`),
  fallback `CI_MERGE_REQUEST_IID`; `None` ⇒ no trend point (nightly, direct
  push) — the run stays in the raw time view and the nightly panel.
- one pushgateway group per MR; `perf-history.json` keeps
  `mr_window: [<iid>, …]` (max `TREND_WINDOW = 20`); the evicted IID's group
  is DELETEd best-effort before the new push.
- curated points: aggregate (`p95/p99/rps/error_rate`) + every scenario whose
  status is `regressed`/`improved` in this run (same rule as the assessment);
  `$scenario` in Grafana queries the label values.
- labels carry `mr` (numeric axis) and `pipeline` (table link); no commit label
  (high cardinality, available in the artifact).

### 2.3 Data model and migrations

None. No DB, no API, no schema migration. `baseline.json` gains fields
(additive); `perf-history.json` gains `mr_window` (additive, ≤100 IIDs).

### 2.4 Main and failure sequences

Main (verdict): gate artifacts → `compare_all` → deltas with references or
`insufficient_data` → markdown/push → history entry → MR-axis trend push when
the merge commit names an MR.
Main (MR tier): label → MR pipeline → `gate:mr` quick stack → RC → merge gate.
Main (telemetry): gate RC → `gate_metrics.py` → pushgateway → Prometheus →
dashboard/alert.

Failures: pushgateway unreachable → `event=gate_metrics skipped`, RC untouched;
baseline unreadable → `insufficient_data` with a log line; label present but MR
pipeline has no backend jobs → gate still builds its own stack (`needs: []`).

### 2.5 Config, security, observability

- Config: label `gate:full`; `PERF_PUSH_URL` reused for gate metrics;
  `GATE_PUSH_URL` optional alias.
- Security: no secrets; the gate stack is ephemeral; the push carries only
  counts/durations.
- Observability: `event=gate_metrics` lines; gauges; dashboard; rule.

## 3. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D1 | Baseline carries `profile/users/run_time`; mismatch ⇒ no baseline | Cross-profile comparison is the root cause of the false regressions in #676 |
| D2 | `error_rate` judged in percentage points against the SLO target | `%` of zero is undefined; the SLO is already absolute |
| D3 | One canonical key `METHOD path`; dedupe with a counter | Two verdicts for one route is a correctness bug |
| D4 | MR tier is opt-in via `gate:full` | Default MR pipelines stay fast; cost is paid only for risky changes |
| D5 | `gate:mr` extends the same script, no second implementation | One gate definition, no drift |
| D6 | Telemetry via the existing pushgateway, best-effort | No new service; failure never changes the gate RC |
| D7 | Alert via Prometheus rule, not a new notifier | Infra already evaluates `alerts.yml`; delivery is a separate decision |
| D8 | Extract `verdict_compare.py` in TASK-0228 | `verdict.py` is over budget and comparison is the part under change |
| D9 | TASK-0228 lands after TASK-0225 | Same file/shape; avoids a rebase of the delta cap |
| D10 | X axis = MR IID, parsed from the merge commit; no run counter | The number maps to a merge a human can open; gaps between IIDs are harmless on a numeric axis |
| D11 | One pushgateway group per MR, window 20, evicted groups DELETEd | Bounded cardinality without a new store; 20 MRs ≈ 4–10 working days, enough for a visible trend |
| D12 | Raw time row stays (collapsed) and nightly load gets its own panel | MR axis answers "which merge", time axis answers "when did it start"; nightly has no MR |

### Alternatives considered

- Second pipeline schedule for MR testing — cost without a signal; rejected.
- Auto-label every `backend/**` MR — doubles gate minutes silently; rejected.
- A separate gate metrics service — new infra for six gauges; rejected.
- Making verdict blocking now — needs G1 + calibration; postponed.

## 4. Tests

### 4.1 AC ↔ test matrix

| AC | Tests |
|----|-------|
| AC1 | TS1 profile mismatch |
| AC2 | TS2 match uses baseline |
| AC3 | TS3 pp rule + boundary |
| AC4 | TS4 normalisation/dedupe |
| AC5 | TS5 `gate:mr` YAML contract |
| AC6 | TS5b no job without label |
| AC7 | TS6 gauges + no-push skip |
| AC8 | TS7 dashboard/rule validity |
| AC9 | docs diff review |
| AC10 | TS9–TS12 MR axis, trend push, retention, dashboard contract |

### 4.2 Red evidence

To be captured per task (TASK-0228/0229/0230/0231) before implementation.
Expected red: `ImportError: verdict_compare` / `verdict_trend`, missing
`gate:mr` key in the parsed YAML, missing `gate_metrics` module, no `mr` field
in the trend body.

### 4.3 Docs-only exception

This DESIGN + SPEC + task files are docs-only and may merge before approval
red evidence exists.

## 5. Refactoring assessment

`verdict.py` 501 lines → extract comparison (~170) into `verdict_compare.py`
and the trend push (~90) into `verdict_trend.py`; target ~250. Remaining growth
trigger: if `verdict.py` still exceeds 400 after TASK-0225 + 0228 + 0231, split
`render_markdown`/`build_push_body` into `verdict_report.py` in a follow-up.
`perf_review.py` untouched.

## 6. Rollout and rollback

- 0228: merge, then the next develop verdict prints
  `reference.kind=none` + `insufficient_data` until 2–3 same-profile runs
  accumulate. Rollback: revert; old artifact shape still readable.
- 0229: no effect until a label is applied; rollback = revert the job block.
- 0230: best-effort push; rollback = revert job step, gauges simply stop.
- 0231: old time panels stay in the collapsed raw row, so a revert restores the
  previous dashboard with no data loss; trend groups in the pushgateway age out
  through the window/retention.

## 7. Task decomposition

`TASK-0228` → `TASK-0229` → `TASK-0230` → `TASK-0231`; 0229 and 0230 may run in
parallel after 0228 if `.gitlab-ci.yml` edits are co-ordinated on one branch.
0231 starts after 0230 (gate gauges) and 0228 (perf artifact fields).

## 8. Open questions

- Gate alert delivery (Telegram/issue) — deliberately deferred; GitLab already
  notifies on a failed develop pipeline.
- Whether `gate:full` should also be allowed on `spike/*` — not needed now.
- Nightly load has no MR: resolved by D12 (own time panel, excluded from the
  MR axis).

## 9. Approval log

Approved: Dmitry 2026-11-14 — "Утверждаю все, но у меня есть замечание по
графикам в Графана." (R1–R6; TASK-0228/0229/0230)

REOPENED 2026-11-14 — R7/D10–D12/TASK-0231 (X axis = MR IID; raw time row;
nightly panel; 0230 loses the dashboard).

Re-approved: Dmitry 2026-11-14 — "я утверждаю рекомендуемый тобой вариант."
(window 10–20 MRs → 20; TASK-0230 reduced; TASK-0231; TASK-0225).
