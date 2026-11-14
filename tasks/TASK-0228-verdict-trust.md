# TASK-0228 — Verdict trust v2: profile-aware references, error-rate points, unique keys

**Spec:** `specs/SPEC-0037-quality-gate-hardening.md` (R1–R3, AC1–AC4)
**Design:** `design/DESIGN-0037-quality-gate-hardening.md` (§2.2, D1–D3, D8)
**Status:** ready (approved, awaiting implementation)
**Level:** standard (behaviour change, perf tooling, 4 files)
**Branch:** `feature/TASK-0228-verdict-trust`
**Created:** 2026-11-14
**Depends on:** TASK-0225 (delta shape; land first or rebase)

## Goal

Make the deterministic verdict compare like with like, so `regressed` means
"the product got slower", not "we changed the profile"/"the reference is zero".

## Non-goals

- Output size/shape of `deltas` beyond the two new fields (TASK-0225).
- Threshold/noise-guard policy, profile sizes, history carry-forward.
- Making the verdict blocking.

## Design

- **Current state (verified 2026-11-14):** `compute_verdict` (`verdict.py:207`)
  takes history entries of the current profile, else falls back to
  `baseline.json`; the baseline has no provenance and was recorded at 50 u ×
  5 min, while the per-merge profile is 20 u × 45 s. `reference == 0` short-
  circuits to `no_reference` (`verdict.py:235`), which makes `error_rate`
  unmeasurable. Locust names routes both as `/path [METHOD]` and
  `METHOD /path`, producing two deltas per endpoint.
- **Target:**
  - `baseline.json` gains `schema: upcp-perf-baseline/v2`, `profile`, `users`,
    `run_time` (values from the documented 2026-10-24 run, `profile=load`).
  - new `tests/performance/verdict_compare.py`: `scenario_key()` normalises to
    `METHOD path`; `reference_for()` uses history → baseline **only on profile
    match** → `None`; `compare_metric()` owns the `up`/`down` rules; for
    `error_rate_pct` it emits `change_pp` and judges against
    `slos.error_rate_pct` (no division by zero).
  - `compute_verdict` delegates to the new module; deltas for `error_rate`
    carry `change_pct: null` + `change_pp`; duplicates are dropped and counted
    in `meta.duplicates`.
  - when no delta has a reference, the verdict is `insufficient_data`
    (`reference.kind = "none"`) instead of a baseline-driven `regressed`.
- **Files/symbols:** `tests/performance/verdict_compare.py` (new),
  `tests/performance/verdict.py` (`compute_verdict`, `_reference_values`
  moved), `tests/performance/results/baseline.json`,
  `tests/quality_gate/test_perf_verdict.py`.
- **Refactor:** extraction per D8; `verdict.py` 501 → ~340 lines.
- **Risks:** first runs become `insufficient_data` until history fills — the
  intended, honest state; document it in `performance-baselines.md`.

## Acceptance Criteria

- [ ] **AC1** Baseline with `profile=load` used for a `verdict` run ⇒
  `reference.kind = "none"`, verdict `insufficient_data`, zero `regressed`
  deltas.
- [ ] **AC2** Baseline with a matching profile ⇒ `reference.kind =
  "baseline"` and normal comparison.
- [ ] **AC3** `error_rate_pct` current 1.5 % vs SLO 1.0 % ⇒ `regressed`,
  `change_pp = 1.5`, `change_pct = null`; current 0 % vs SLO 1.0 % ⇒
  `unchanged`, never `no_reference`.
- [ ] **AC4** `/api/v1/projects [POST]` and `POST /api/v1/projects` ⇒ one
  delta, `meta.duplicates >= 1`.
- [ ] **AC5** History of the current profile still wins over the baseline.
- [ ] **AC6** `tests/quality_gate` stays green; `verdict.py` < 400 lines.

## Tests (red first)

`tests/quality_gate/test_perf_verdict.py`:

- T1 profile mismatch ⇒ `insufficient_data`, `reference.kind == "none"`.
- T2 profile match ⇒ `baseline` reference.
- T3 error-rate pp: 1.5 %/1.0 % ⇒ regressed; 0 %/1.0 % ⇒ unchanged;
  boundary exactly 1.0 % ⇒ unchanged.
- T4 key normalisation: both forms collapse; `POST`/`post` case folded.
- T5 duplicates counted, first occurrence kept.
- T6 history of the current profile wins over a matching baseline.

Contract: existing `upcp-perf-verdict/v1` keys unchanged; new keys additive
(`change_pp`, `meta.duplicates`).

## Verification

```bash
python -m pytest tests/quality_gate -q --no-cov -o pythonpath=
python tests/performance/verdict.py --results tests/performance/results \
  --profile verdict --out-dir /tmp/verdict-check     # inspect reference.kind
```

Live: the next develop `perf:verdict` shows `reference.kind=none` +
`insufficient_data` until 2–3 same-profile runs exist, then `rolling_median`.

## Design gate

Approved: Dmitry 2026-11-14 — "Утверждаю все, но у меня есть замечание по
графикам в Графана." (R1–R3; the dashboard remark reopens TASK-0230/0231 only)
