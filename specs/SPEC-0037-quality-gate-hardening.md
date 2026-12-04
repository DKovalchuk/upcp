# SPEC-0037 — Quality gate hardening: trustworthy verdict, MR tier, gate telemetry

**Status:** approved
**Created:** 2026-11-14
**Owner:** Dmitry
**Source:** Dmitry 2026-11-14: «Что у нас осталось по quality gate? … предложения»;
selected items 1, 3, 4 (race contour is SPEC-0036, no duplicate)
**Vision:** `docs/14-dev-infra-vision.md`
**Design:** `design/DESIGN-0037-quality-gate-hardening.md`
**Tasks:** TASK-0228, TASK-0229, TASK-0230, TASK-0231

> Reading guide: R = requirement, AC = acceptance criterion, TS = test in §8,
> D = decision (design doc). Keep ≤ 250 lines.

## 1. Problem

| # | Problem | Evidence | Consequence |
|---|---------|----------|-------------|
| P1 | Verdict references are not comparable | `tests/performance/results/baseline.json` holds only `timestamp` + `results` (no profile/users/run_time); it was recorded at 50 users × 5 min, while the per-merge profile is 20 × 45 s. Pipeline #676 → `regressed` with −34…−60 % rps and simultaneously −63…−96 % p95 on the same routes | False regressions train everyone to ignore the verdict |
| P2 | `error_rate` is structurally unmeasurable | `verdict.py` emits `no_reference` when `reference == 0`; history error rates are `0.0` → 2930 of 2988 deltas were `no_reference` in #676/#681 | An error-rate regression can never be reported by the metric built for it |
| P3 | One endpoint, two keys | `POST /api/v1/projects` appears as `/api/v1/projects [POST]` (p95 ref 410) and `POST /api/v1/projects` (p95 ref 680) | Two verdicts for one route in the same report |
| P4 | Regression is discovered after merge | `quality:gate` runs only on `develop` and the nightly schedule (`workflow.rules`; `docs/ops/ci-quality-gates.md` §1) | A risky MR is measured on `develop`, after it already landed |
| P5 | The gate is silent | Output = `quality-report.{md,json}` artifacts; no metrics, no trend, no red-count | «Flake or break» is argued from logs; gate cost/duration cannot be trended |

Race coverage is **not** a new problem: SPEC-0036 is merged (`tests/race/`,
oracles, harness) and tasks TASK-0222 (`race:hunt` job) / TASK-0223 (smoke in
`quality:gate`) are `ready`. This spec does not duplicate them.

## 2. Goal

- **G1.** The verdict compares only like with like: baseline used only when
  its profile matches, `error_rate` judged in percentage points, one key per
  endpoint.
- **G2.** A risky MR can run the full quick gate **before** merge, on demand,
  without slowing the default MR pipeline.
- **G3.** A finished develop gate leaves metrics: duration, RC per suite, red
  count, a two-consecutive-reds alert rule (the panel is TASK-0231).
- **G4.** No new services, no new Python dependencies, no gate policy change
  (verdict stays advisory; gate stays hard).
- **G5.** Periodic measurements are compared **per merge request**, not on a
  calendar axis: the X axis is the MR IID, so consecutive merges sit next to
  each other and the slope reads as the effect of one feature; runs without an
  MR (nightly load, maintenance pushes) stay on a separate time view.

## 3. Non-goals

- Making the perf verdict blocking (needs G1 + a calibration window).
- Changing thresholds, the MAD noise guard, or profile sizes.
- Changing the shape of `deltas` for readability — that is TASK-0225.
- Implementing or re-specifying SPEC-0036 race work.
- Email/Telegram delivery of gate alerts (GitLab already notifies on a failed
  develop pipeline; telemetry adds the trend, not a second pager).

## 4. Methods

- **M1 (P1–P3):** baseline carries provenance; reference selection checks
  `profile`; `error_rate` gets an absolute-point rule against the SLO target;
  scenario keys normalise to `METHOD path`.
- **M2 (P4):** a `gate:mr` job reuses the existing `quality:gate` script,
  triggered only by the `gate:full` label on an MR — opt-in, no default cost.
- **M3 (P5):** `gate_metrics.py` reads `quality-report.json` + RCs and pushes
  `upcp_gate_*` to the existing dev pushgateway; `alerts.yml` gets
  `GateRedTwice` (the gate panel is built in TASK-0231 on the MR axis).

- **M4 (G5):** every periodic run is pushed as a point labelled with its MR
  IID (parsed from the merge commit `See merge request …!N`, fallback
  `CI_MERGE_REQUEST_IID`); dashboards plot X = IID on an XY chart, keep a
  collapsed raw time row, and give nightly load its own time panel.

Alternatives rejected: a second pipeline schedule for MRs (cost without a
signal), making the label implicit for `backend/**` (silently doubles gate
minutes), a separate metrics service (new infra for six gauges), a run-index
axis instead of the MR IID (correct but unreadable: the number does not map to
a merge).

## 5. Architecture and design

See `design/DESIGN-0037-quality-gate-hardening.md`. In one line: the verdict
gains a provenance-aware reference layer (extracted from the 500-line
`verdict.py`), CI gains one opt-in job, and the gate gains six gauges plus a
panel and one alert rule. Nothing crosses a bounded context; no DB, no API.

## 6. Requirements (Given/When/Then)

- **R1** Given a run whose profile has no history and a baseline recorded under
  another profile, when `compute_verdict` builds a reference, then the baseline
  is ignored, `reference.kind = "none"`, the verdict is `insufficient_data`,
  and no delta is `regressed`.
- **R2** Given `error_rate` reference `0.0` and current `1.5 %`, when judged,
  then status is derived from percentage points against the SLO target
  (`1.5 > 1.0` ⇒ `regressed`) and `change_pp` is populated; `change_pct` is
  `null` for that metric.
- **R3** Given the same endpoint under `/path [METHOD]` and `METHOD /path`,
  when the verdict is built, then exactly one delta per `(method, path)`
  remains.
- **R4** Given an MR labelled `gate:full`, when its pipeline runs, then a
  `gate:mr` job executes the quick gate on the MR commit; without the label no
  such job is created.
- **R5** Given a finished `quality:gate` on `develop`, when it ends, then
  `upcp_gate_*` gauges are pushed best-effort (an unreachable pushgateway never
  changes the gate RC).
- **R6** Given two consecutive red develop gates, when Prometheus evaluates,
  then `GateRedTwice` is firing and visible in Grafana; one red is not.
- **R7** Given a develop run whose merge commit carries
  `See merge request …!N`, when the run is published, then the trend point is
  labelled with `mr="N"` and the dashboard plots it on an X axis of MR IIDs;
  a run without an MR (schedule, direct push) is excluded from that axis and
  appears only in the raw time view / nightly panel.

## 7. Acceptance criteria

- [ ] **AC1** Baseline with a different profile ⇒ `insufficient_data`,
  `reference.kind = "none"` (no `regressed`).
- [ ] **AC2** Baseline with a matching profile is still used
  (`reference.kind = "baseline"`).
- [ ] **AC3** `error_rate` deltas carry `change_pp` and are judged against
  `slos.error_rate_pct`; zero reference no longer yields `no_reference`.
- [ ] **AC4** Duplicate endpoint forms collapse to one delta key.
- [ ] **AC5** `gate:mr` exists with `rules: if: $CI_MERGE_REQUEST_LABELS =~
  /gate:full/`, `allow_failure: false`, quick profile, and the same script as
  `quality:gate`.
- [ ] **AC6** A plain MR pipeline contains no `gate:mr` job.
- [ ] **AC7** `gate_metrics.py` emits the six `upcp_gate_*` gauges from a real
  `quality-report.json` and skips silently without a push URL.
- [ ] **AC8** The «Quality Gate» dashboard JSON and the `GateRedTwice` rule are
  valid and provisioned in the dev contour.
- [ ] **AC9** Docs updated: `docs/ops/ci-quality-gates.md`,
  `docs/testing/performance-baselines.md`, `docs/ops/grafana-dashboards.md`,
  `CHANGELOG.md`.
- [ ] **AC10** `upcp_perf_point` / `upcp_gate_point` carry `mr="<iid>"`; the
  X axis of the main panels is the MR IID (XY chart), the raw time row stays
  collapsed, nightly load has its own time panel, and only the last
  `TREND_WINDOW = 20` MR groups are kept in the pushgateway.

## 8. Testing and verification

| ID | Test | Level |
|----|------|-------|
| TS1 | profile mismatch ⇒ `insufficient_data` | unit |
| TS2 | profile match ⇒ baseline reference | unit |
| TS3 | `error_rate` pp rule incl. boundary 1.0 % | unit |
| TS4 | key normalisation + dedupe (both forms, method case) | unit |
| TS5 | `gate:mr` rules and absence in a plain MR pipeline | contract (YAML) |
| TS6 | `gate_metrics.py` gauges from a fixture report; no-push skip | unit |
| TS7 | dashboard JSON parses; alert rule YAML has `GateRedTwice` | contract |
| TS8 | existing `tests/quality_gate` suite stays green (67) | regression |
| TS9 | MR IID parsed from `See merge request …!N`; absent → `None`; `CI_MERGE_REQUEST_IID` fallback | unit |
| TS10 | trend push body: one point per `(scenario, metric)` with `mr` label; group path contains the IID | unit |
| TS11 | retention: the group for `mr` older than the 100-entry window is DELETEd, best-effort | unit |
| TS12 | dashboard JSON: main panels are `xychart` with `x = mr`, raw row collapsed, nightly panel time-based | contract |

Live verification: one develop gate pushes `upcp_gate_*` visible in Prometheus
(`upcp_gate_red`, `upcp_gate_duration_seconds`); one labelled MR shows
`gate:mr` and blocks merge on red.

## 9. Practices

TDD red-first per task; extract before extending (`verdict.py` 501 lines is
already over the 300-line budget); no new dependency; YAML/JSON contracts are
tested as text (no CI runner needed); docs synced in the same MR.

## 10. Token economy and efficiency

One spec + one design instead of three feature specs; tasks are 70–100 lines;
implementation touches no model-facing prompt except the skill note about
`change_pp` in the pack (TASK-0228).

## 11. Risks and mitigations

| Risk | Mitigation |
|------|------------|
| Baseline regeneration loses comparability | Keep the old numbers, add provenance from the documented 2026-10-24 run; profile mismatch is the intended outcome until history fills |
| `gate:mr` cost surprises | Opt-in label only; documented ~7–10 min; no automatic label on `backend/**` |
| Pushgateway unreachable in CI | Best-effort push, exit code untouched (same rule as `perf:verdict`) |
| Label typo silently skips the gate | Job rule + docs + MR template hint; absence is visible in the pipeline graph |
| Alert rule without a receiver is noise-free but invisible | Panel + alert list in Grafana; receiver is a separate decision |

## 12. Definition of Done

AC1–AC9 green with tests; `tests/quality_gate` green; ruff/mypy clean for
touched Python; docs and `PROJECT_STATUS.md` updated; one develop pipeline
proves the metrics push; evidence in each task file.

## 13. Task decomposition

| Task | Scope | Level |
|------|-------|-------|
| TASK-0228 | Verdict trust v2: baseline provenance, error_rate pp, key normalisation, `verdict_compare.py` extraction | standard |
| TASK-0229 | `gate:mr` opt-in MR tier | standard |
| TASK-0230 | `upcp_gate_*` metrics and `GateRedTwice` (dashboard moved to 0231) | standard |
| TASK-0231 | MR-axis trend series + «Perf Trends» / «Quality Gate» dashboards | feature |

Order: 0228 (after TASK-0225 lands the delta shape), then 0229 and 0230 in
parallel — they touch `.gitlab-ci.yml` in different jobs, so coordinate on one
branch if done together. 0231 depends on 0230's gauges for the gate dashboard
and on 0228's artifact for the perf points.

## Design gate

Approved: Dmitry 2026-11-14 — "Утверждаю все, но у меня есть замечание по графикам в Графана." (R1–R6, TASK-0228/0229/0230)

REOPENED 2026-11-14 — R7 / TASK-0231 (X axis = MR IID, raw time row, nightly
panel; TASK-0230 loses the dashboard).

Re-approved: Dmitry 2026-11-14 — "я утверждаю рекомендуемый тобой вариант."
(R7, TASK-0230 reduced, TASK-0231, TASK-0225; trend window 10–20 MRs → 20)
