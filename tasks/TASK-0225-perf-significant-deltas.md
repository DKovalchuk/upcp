# TASK-0225 — Significant deltas in the perf verdict

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md` (R5, AC1)
**Design:** `design/DESIGN-0035-quality-gate-perf-assessment.md` §2.2 (verdict contract)
**Status:** ready (approved, awaiting implementation)
**Level:** standard (behaviour change, 2 files, one context — test tooling)
**Branch:** `feature/TASK-0225-perf-significant-deltas`
**Created:** 2026-11-14

## Goal

Keep the per-merge verdict readable and cheap: `deltas` carries **every**
regressed/improved endpoint plus a bounded top-N of unchanged ones, while the
full per-scenario metrics stay in the artifact so the dashboard and the
history keep their complete series.

## Non-goals

- Changing thresholds, the noise guard, or the verdict decision itself.
- Changing `perf-history.json` (it already stores per-scenario results).
- Dropping data: full metrics remain in the artifact and in the gate CSVs.

## Design

> Standard level: `## Design` is the design artifact (no separate DESIGN doc).

- **Current state:** `tests/performance/verdict.py::compute_verdict` emits one
  delta per `(scenario, metric)` — on the first develop run (pipeline 676 /
  job 5569) that was **2988 deltas** (747 endpoints × 4 metrics). The
  markdown report dumps all of them and the perf-review prompt only sees a
  4 000-char excerpt, i.e. mostly unchanged noise. `build_push_body` reads
  `deltas`, so the push happens to carry every scenario today.
- **Target contract (`upcp-perf-verdict/v1`, additive):**
  - `deltas` = all `regressed` + all `improved` + at most
    `UNCHANGED_LIMIT = 20` `unchanged` entries sorted by `|change_pct|` desc;
    `no_reference` entries are excluded (counted only).
  - new `summary`: `{"scenarios", "deltas_total", "regressed", "improved",
    "unchanged", "no_reference", "truncated"}`; `truncated` is `true` only
    when something was cut.
  - new `scenarios`: the full current run — `[{scenario, p50_ms, p95_ms,
    p99_ms, rps, error_rate_pct, total_requests}]` — the metric source for the
    push body.
  - markdown: table limited to `deltas` + a footer
    `_N unchanged and M without reference not shown; full metrics in
    perf-history.json_`.
  - `build_push_body` prefers `scenarios` and falls back to `deltas` for
    artifacts produced before this change (old artifacts keep working).
- **Files/symbols:** `tests/performance/verdict.py` (`compute_verdict`,
  `render_markdown`, `build_push_body`, new `UNCHANGED_LIMIT`);
  `tests/quality_gate/test_perf_verdict.py`,
  `tests/quality_gate/test_perf_metrics_contract.py` (push body source).
- **Test matrix:** AC ↔ test below; positive / negative / boundary.
- **Refactor check:** `verdict.py` grows by ~40 lines (currently ~500) — below
  the next split trigger; no refactor now.
- **Risks:** the dashboard loses a series if `scenarios` is not emitted for
  every scenario → AC2 test; old artifacts without `scenarios` → fallback test.

## Acceptance Criteria

- [x] **AC1** `deltas` contains all regressed and improved entries plus at most
      20 unchanged (ordered by `|change_pct|` desc); `summary.truncated` is
      `true` iff entries were cut; counts add up to `deltas_total`.
- [x] **AC2** `scenarios` lists every scenario from the current run;
      `build_push_body` emits `upcp_perf_p95_ms|p99_ms|rps|error_rate_pct` for
      **all** of them, including scenarios whose deltas were truncated.
- [x] **AC3** `render_markdown` shows only `deltas` and a footer with the
      hidden counts; no table with thousands of rows.
- [x] **AC4** Backward compatibility: `build_push_body` on an artifact without
      `scenarios` (today's shape) still emits the delta scenarios.
- [x] **AC5** `perf-history.json` shape unchanged; CLI exit codes unchanged.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_deltas_keep_all_significant_and_cap_unchanged` (50 unchanged + 2 regressed + 1 improved → 23 entries) | unit | AC1 |
| T2 | `test_deltas_boundary_exactly_20_unchanged_not_truncated` | unit (boundary) | AC1 |
| T3 | `test_push_body_emits_every_scenario_from_scenarios` (truncated scenario still pushed) | unit | AC2 |
| T4 | `test_markdown_footer_reports_hidden_counts` | unit | AC3 |
| T5 | `test_push_body_falls_back_to_deltas_for_old_artifacts` | unit (negative/compat) | AC4 |
| T6 | `test_history_shape_unchanged` | unit | AC5 |

Red evidence: the five new tests plus the adjusted cap expectation fail before
the implementation (TDD red phase, attached to the implementation MR).

## As-built (2026-11-14)

- Red: 4 failed (`deltas` cap, boundary 20, push-from-`scenarios`, markdown
  footer); green after implementation: `tests/quality_gate` — **73 passed**
  (67 + 6 new).
- `UNCHANGED_LIMIT = 20`, `summary` counters, `scenarios[]` (full run),
  markdown footer, push body prefers `scenarios` and falls back to `deltas`
  for pre-0225 artifacts.
- No deviations from the design; `perf-history.json` shape untouched.

## Open questions

None. `UNCHANGED_LIMIT = 20` is a module constant (D1), deliberately not a
config surface until calibration shows a different number is needed.

## Design gate

- Level: standard
- Design: this section
- Red evidence: pending implementation (tests T1–T6 written first)
- Open questions: 0
- Review: —
- Approved: Dmitry 2026-11-14 — "я утверждаю рекомендуемый тобой вариант."
- Approved scope: full task (AC1–AC5, tests T1–T6)
- Reopen: material change → `REOPENED` + new approval

## DoD

- [ ] AC1–AC5 satisfied with evidence (unit tests + artifact from a develop run).
- [ ] Design approved before the first production-code commit.
- [ ] Tests green; ruff clean.
- [ ] Docs (`docs/testing/performance-baselines.md` §3, DESIGN-0035 §2.2
      as-built) updated.
- [ ] No secrets introduced.
- [ ] Task status and `PROJECT_STATUS.md` updated.

## Evidence

- First develop verdict (pipeline 676, job 5569): 2988 deltas, markdown table
  with thousands of rows, prompt excerpt dominated by unchanged noise.
