# TASK-0213 — Perf verdict engine + repeats + `verdict` profile

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md`
**Design:** `design/DESIGN-0035-quality-gate-perf-assessment.md`
**Status:** done
**Level:** feature (inherits SPEC-0035 gate)
**Branch:** `feature/TASK-0213-perf-verdict-engine`
**Created:** 2026-11-13

## Goal

A deterministic verdict engine that turns one perf run (possibly repeated)
plus bounded history into `perf-verdict.{json,md}` + `perf-history.json` +
Prometheus exposition, with noise-resistant, testable rules.

## Non-goals

- CI wiring (TASK-0214), pushgateway/dashboard (TASK-0215/0216), agent (0217).
- Refactoring `analyzer.py` (accepted debt, DESIGN §5).

## Design

- **Current state:** `runner.py` runs a profile once and analyzes only the
  last CSV; `analyzer.compare_with_baseline` uses a flat 20% threshold on a
  stale baseline; `sli_slo.yaml` already defines regression percentages.
- **Target:** new `tests/performance/verdict.py` with pure functions —
  `aggregate_repeats`, `build_history_entry`, `append_history`,
  `compute_verdict`, `render_markdown`, `build_push_body`, `main`;
  `profiles.yaml` gains `verdict` (20 users, 45 s, `repeats: 3`);
  `runner.run_profile` honors `repeats` (CSV prefix includes
  `r<index>`); post-run analysis aggregates repeats when `repeats > 1`.
- **Contracts:** verdict/history schemas and CLI in DESIGN §2.2; exit 0 on
  any verdict, exit 2 on malformed input with no partial artifacts.
- **Files/symbols:** `tests/performance/verdict.py` (new),
  `tests/performance/runner.py` (`run_profile`), `config/profiles.yaml`.
- **Test matrix:** see Tests below; positive/negative/boundary across unit.
- **Refactor check:** no (new module).
- **Risks:** median across 3 short runs may still be noisy → MAD guard and
  advisory policy; calibrate in TASK-0218 baseline doc.

## Acceptance Criteria

- [ ] **AC1** `aggregate_repeats` returns per-scenario medians (p50/p95/p99,
      rps, error rate, request sums) across ≥1 repeat runs.
- [ ] **AC2** `compute_verdict` uses the rolling reference (median of ≤5
      history entries, same profile), falls back to baseline, then to
      `insufficient_data`.
- [ ] **AC3** Noise guard: status `unchanged` when |Δ| ≤ max(threshold,
      2×MAD); strict `>` for regressed/improved; exactly-at-threshold is
      unchanged.
- [ ] **AC4** Markdown renders verdict, reference kind, deltas table, and
      advisory note; JSON matches `upcp-perf-verdict/v1`.
- [ ] **AC5** Push body is valid text exposition with escaped label values
      and the `upcp_perf_*` family from DESIGN §2.2.
- [ ] **AC6** `main` exits 2 and writes nothing on missing/malformed CSV;
      exits 0 with artifacts otherwise.
- [ ] **AC7** `profiles.yaml` has `verdict` with `repeats: 3`;
      `runner.run_profile` produces one CSV per repeat and aggregates them.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_median_across_repeats` | unit | AC1 |
| T2 | `test_rolling_reference_uses_median_of_history` | unit | AC2 |
| T3 | `test_baseline_fallback_when_history_missing` | unit | AC2 |
| T4 | `test_insufficient_data_without_history_or_baseline` | unit | AC2 |
| T5 | `test_noise_guard_keeps_status_unchanged` | unit | AC3 |
| T6 | `test_threshold_boundary_is_unchanged` | unit | AC3 |
| T7 | `test_markdown_render_contains_verdict_and_deltas` | unit | AC4 |
| T8 | `test_push_body_escapes_label_values` | unit | AC5 |
| T9 | `test_malformed_csv_exit2_no_artifacts` | unit | AC6 |
| T10 | `test_verdict_profile_has_repeats` | unit | AC7 |

Red evidence: `tests/quality_gate/test_perf_verdict.py` — collection error
(`ModuleNotFoundError: tests.performance.verdict`).

## Open questions

None.

## Design gate

- Level: feature
- Design: `design/DESIGN-0035-quality-gate-perf-assessment.md` §2.2, §3
- Red evidence: `tests/quality_gate/test_perf_verdict.py` — 0 collected
  (module absent)
- Review: 2026-11-13
- Approved: Dmitry 2026-11-13 — "Подтверждаю." (inherits SPEC-0035)
- Approved scope: AC1–AC7, D2–D5

## DoD

- [ ] AC1–AC7 with evidence.
- [ ] Tests green; lint green.
- [ ] Docs (`docs/testing/performance-baselines.md` inputs) updated in 0218.
- [ ] No secrets introduced.

## Evidence
- Green 2026-11-13: `pytest tests/quality_gate/test_perf_verdict.py` — **16 passed** (red was collection error). `ruff check` clean. Fixture rehearsal: `verdict.py` rc=0, `perf-verdict.json/.md` written, verdict `regressed` detected vs baseline.

- Red 2026-11-13: `ImportError: cannot import name 'verdict' from
  'tests.performance'` → collection ERROR for
  `tests/quality_gate/test_perf_verdict.py` (0 collected).
