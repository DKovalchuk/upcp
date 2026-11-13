# TASK-0214 — CI `perf:verdict` job + history carry-forward + nightly load path

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md`
**Design:** `design/DESIGN-0035-quality-gate-perf-assessment.md`
**Status:** in_progress
**Level:** feature (inherits SPEC-0035 gate)
**Branch:** `feature/TASK-0214-ci-perf-verdict`
**Created:** 2026-11-13
**Depends on:** TASK-0213

## Goal

A cheap, advisory `perf:verdict` job that runs on every develop pipeline
(profile `verdict`) and on the nightly schedule (profile `load`), consumes the
`quality:gate` perf artifacts, carries history forward through its own
artifacts, and emits `perf-verdict.{json,md}` + `perf-history.json`.

## Non-goals

- Pushgateway/dashboard (TASK-0215/0216) — the push step stays behind a
  `--push-url` value that is empty until then.
- Changing gate gating semantics (`RC_PERF` untouched).

## Design

- **Current state:** `quality:gate` stores `tests/performance/results/` as
  artifacts (30 days); nothing consumes them; nightly load is report-only.
- **Target:** job in stage `quality` after the gate:

  ```yaml
  perf:verdict:
    stage: quality
    image: python:3.12-slim@sha256:<pinned>
    needs: [{job: quality:gate, artifacts: true}]
    allow_failure: true
    rules: [schedule → PROFILE=load, develop → PROFILE=verdict]
    script: fetch previous perf-history.json (best-effort) → verdict.py → push (if URL)
    artifacts: {when: always, paths: [perf-verdict.json, perf-verdict.md, perf-history.json], expire_in: 90 days}
  ```

  History fetch:
  `GET $CI_API_V4_URL/projects/$CI_PROJECT_ID/jobs/artifacts/$CI_DEFAULT_BRANCH/raw/perf-history.json?job=perf:verdict`
  with `JOB-TOKEN: $CI_JOB_TOKEN`; any failure is non-fatal (verdict falls back
  to baseline/`insufficient_data`).
- **Failure sequence:** missing artifacts from `needs` → job exits 2 and
  writes a short diagnostic artifact (`perf-verdict-error.txt`); never affects
  the pipeline (allow_failure, not in `GATE`).
- **Files:** `.gitlab-ci.yml` (new job), `tests/quality_gate/test_ci_perf_verdict_contract.py` (new).
- **Refactor check:** no.
- **Risks:** `jobs/artifacts` may reject `CI_JOB_TOKEN` → verified in
  rehearsal; fallback documented (no new secret without Dmitry's approval).

## Acceptance Criteria

- [ ] **AC1** `perf:verdict` job exists with `needs: quality:gate`
      (artifacts), develop + schedule rules, `allow_failure: true`, and is not
      referenced in the gate RC expression.
- [ ] **AC2** Schedule runs pass `PROFILE=load`; develop runs
      `PROFILE=verdict`; both invoke the same `verdict.py` path.
- [ ] **AC3** Previous `perf-history.json` is fetched best-effort and passed
      as `--history-in`; absence does not fail the job.
- [ ] **AC4** Artifacts (`perf-verdict.json`, `perf-verdict.md`,
      `perf-history.json`) are produced `when: always` and retained 90 days.
- [ ] **AC5** Contract test asserts AC1–AC2 from the parsed YAML (and fails
      if the job is removed or `needs` loses artifacts).

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_job_contract` (job exists, needs artifacts, rules, allow_failure) | contract | AC1, AC2 |
| T2 | `test_job_not_in_gate_rc` | contract | AC1 |
| T3 | `test_schedule_profile_is_load` | contract | AC2 |
| T4 | local rehearsal: fixtures + `JOB-TOKEN` unset → verdict written | integration (manual) | AC3, AC4 |

Red evidence: `tests/quality_gate/test_ci_perf_verdict_contract.py` —
`AssertionError`/`KeyError: 'perf:verdict'` (job absent).

## Open questions

None.

## Design gate

- Level: feature
- Design: DESIGN-0035 §2.2 (CI contract), D1, D5
- Red evidence: `test_ci_perf_verdict_contract.py` — job absent (red)
- Review: 2026-11-13
- Approved: Dmitry 2026-11-13 — "Подтверждаю." (inherits SPEC-0035)
- Approved scope: AC1–AC5

## DoD

- [ ] AC1–AC5 with evidence.
- [ ] `docs/ops/ci-quality-gates.md` updated in TASK-0218.
- [ ] No secrets introduced.

## Evidence
- Green (contracts) 2026-11-13: `test_ci_perf_verdict_contract.py` — **5 passed**; local rehearsal of the verdict path rc=0.
- Pending: first develop pipeline — live `JOB-TOKEN` history fetch and artifact upload (AC3/AC4 evidence).

- Red 2026-11-13: 4 FAILED in `test_ci_perf_verdict_contract.py`
  (job absent: needs/advisory/rules/artifacts); the negative RC assertion
  passes as expected.
