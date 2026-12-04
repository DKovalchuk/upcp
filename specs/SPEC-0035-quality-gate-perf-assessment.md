# SPEC-0035 — Quality gate performance assessment per develop merge

**Status:** draft (design review pending)
**Created:** 2026-11-13
**Owner:** Dmitry
**Source:** Dmitry 2026-11-13 request: «Этап оценки производительности должен давать
свою оценку изменению производительности при внедрении фичи в основную ветку
разработки… инструменты визуализации, анализа, отчётов… отдельный анализ
инструментария GitLab для всех процессов»
**Vision:** `docs/14-dev-infra-vision.md`
**Design:** `design/DESIGN-0035-quality-gate-perf-assessment.md`
**Tasks:** TASK-0212 … TASK-0218

> Reading guide: §4 methods, R = requirement, AC = acceptance criterion,
> TS = test in §8, D = decision (design doc). Keep ≤ 250 lines.

## 1. Problem

| # | Problem | Evidence | Consequence |
|---|---------|----------|-------------|
| P1 | Perf results are not attributed to a merge | `quality:gate` runs perf smoke (quick) / load (nightly) and writes `quality-report.*`; no commit/MR attribution or verdict exists in the repo | A regression is noticed only by a human or at the next nightly run; “which feature caused it” is unanswerable |
| P2 | CI does not accumulate history | `tests/performance/results/trend_history.json` last commit 2026-10-24; only manual `--save-baseline`/append updates it; CI artifacts expire in 30 days | No dynamics, stale baselines, no noise calibration |
| P3 | No visual time series for perf runs | Grafana dashboards cover runtime metrics only; pushgateway exists only in the test contour (security suite, TASK-0158) | Trends are invisible; comparisons are manual |
| P4 | Nightly load is unprocessed | `PERF_P=load` is report-only; the markdown report is never turned into metrics/analytics/digest | The most representative run produces no trackable record |
| P5 | No analysis layer | Reports are tables of numbers | No narrative: what changed, why it matters, what to do |
| P6 | GitLab tooling is underused undocumented | No inventory existed; artifacts/notes/jobs APIs unused for reporting | Mechanisms get reinvented per task |

## 2. Goal

- **G1.** Every develop merge (incl. batch merges) gets a deterministic perf
  verdict — `improved | neutral | regressed | insufficient_data` — in the same
  pipeline, advisory (does not block deploy).
- **G2.** Nightly full-load runs produce the same verdict/history/metrics
  artifacts (one processing path, two profiles).
- **G3.** History accumulates automatically per profile and is visualized as
  Grafana time series in the dev observability contour.
- **G4.** An LLM agent publishes a human-readable assessment per accepted
  verdict to GitLab (journal issue + merged-MR notes), doing deterministic
  work locally and one model call per pipeline.
- **G5.** Documentation is current: performance baselines/budgets
  (closes TASK-0163), quality-gate ops doc, Grafana doc, GitLab tooling
  inventory.

## 3. Non-goals

- No hard gating — the verdict is advisory until noise is calibrated on
  collected history (policy unchanged from SPEC-0024 for load).
- No changes to product runtime instrumentation or existing dashboards.
- No per-MR perf runs; no Premium GitLab features; no GitLab Pages.
- No bot commits/auto-merge of history into `develop`.

## 4. Methods

- **M1 Deterministic verdict engine** — median across repeats + rolling
  reference + noise guard. Rationale: noise resistance without statistics
  infrastructure.
- **M2 History carry-forward via CI artifacts** — each run reads the newest
  previous `perf-history.json`, appends, caps at 5, ships it in its own
  artifacts. Rationale: durable across pipelines without git writes or extra
  branches.
- **M3 Pushgateway in the dev contour** — same pattern as `tests/security`
  (TASK-0158). Rationale: one known mechanism, no new datastore.
- **M4 Dev-only Grafana provider** — dashboard lives in `dashboards/dev` +
  `provisioning/dashboards/dev.yaml`, mounted only by the dev compose.
  Rationale: avoid permanently-empty panels on stage (TASK-0182 lesson).
- **M5 LLM as a narrative layer only** — the model never computes numbers;
  a projection script prepares a bounded pack, one model call renders the
  assessment from `docs/templates/PERF-ASSESSMENT-template.md`.
- **M6 GitLab as publication medium** — issue journal + merged-MR notes via
  REST API; tool inventory in `docs/ops/gitlab-tooling.md`.

Alternatives rejected: hard gate now (noise uncalibrated); history in git via
bot commits (loop risk on `develop`); LLM inside CI (extra secret + API
dependency in a hard gate); Prometheus as verdict reference source (the gate
must not depend on the monitoring contour being up).

## 5. Architecture and design

```text
quality:gate (develop/schedule)
  └─ perf run (verdict profile ×3 repeats | load) → tests/performance/results/*.csv
        ↓ artifacts
perf:verdict job (needs quality:gate)
  ├─ reads newest *_stats.csv (all repeats) + baseline.json
  ├─ reads previous perf-history.json (jobs artifacts API, best-effort)
  ├─ writes perf-verdict.{json,md} + perf-history.json
  └─ PUT upcp_perf_* gauges → pushgateway (dev) [best-effort]
        ↓                                   ↓
  GitLab artifacts                     Prometheus(dev) → Grafana «Perf Trends»
        ↓
Qwen Code agent (qwen serve Scheduled Task, gate = perf_review.py gate)
  ├─ prepare (local): new pipelines, verdict artifacts, merged MRs, diffstat
  ├─ 1 model call → assessment markdown (template)
  └─ publish (deterministic): journal issue note + merged-MR notes, cursor++
```

Contracts and IDs: `perf-verdict/v1`, `perf-history/v1`, metric family
`upcp_perf_*`, CLI exit codes — see DESIGN-0035 §2.2.

## 6. Requirements (Given/When/Then)

- **R1.** Given a green develop pipeline, When `quality:gate` finishes, Then
  `perf:verdict` runs and emits `perf-verdict.json`, `perf-verdict.md`,
  `perf-history.json` regardless of the verdict itself. → AC1, AC2
- **R2.** Given ≥1 previous history entry for the profile, When computing,
  Then the reference is the per-endpoint median of the last ≤5 entries. → AC1
- **R3.** Given neither history nor baseline, When computing, Then
  `verdict=insufficient_data` (never `regressed`). → AC1
- **R4.** Given |Δ| ≤ max(threshold, 2×MAD), When computing, Then the metric
  status is `unchanged`. → AC1
- **R5.** Given Δ beyond threshold and noise, When computing, Then the
  endpoint appears in `regressions`/`improvements` with reference, current,
  change. → AC1
- **R6.** Given an unreachable pushgateway, When pushing, Then exit code stays
  0 with a warning (observability must never break the pipeline). → AC4
- **R7.** Given the nightly full pipeline, When the load profile completes,
  Then the same verdict/history/push path runs with `profile=load`,
  report-only. → AC3
- **R8.** Given new unprocessed verdict artifacts, When the agent gate runs,
  Then `prepare` builds a compact pack and exactly one model call yields an
  assessment; `publish` posts one journal note and one note per merged MR,
  then advances the cursor. → AC6
- **R9.** Given no new artifacts, When the gate runs, Then it prints nothing
  and exits 0 — no model turn. → AC6
- **R10.** Given a failed publish target, When publishing, Then the cursor is
  NOT advanced for that pipeline and the failure is reported. → AC6
- **R11 (negative).** Given a missing/malformed stats CSV, When
  `perf:verdict` runs, Then it exits 2 with a clear error and writes no
  partial artifact. → AC1
- **R12 (boundary).** Given Δ exactly at threshold, When computing, Then the
  status is `unchanged` (strict `>` required). → AC1

## 7. Acceptance criteria

- **AC1.** Verdict engine covered by unit tests (repeats median, rolling
  reference, noise guard, insufficient data, boundary, markdown + push body,
  malformed input) — `tests/quality_gate/test_perf_verdict.py`.
- **AC2.** CI contract test asserts the `perf:verdict` job exists with
  `needs: quality:gate` (artifacts) and both rules (develop + schedule), and
  that it is not part of the gate RC — `tests/quality_gate/test_ci_perf_verdict_contract.py`.
- **AC3.** `verdict` profile exists in `profiles.yaml` with `repeats: 3`;
  nightly load flows through the same summary path (CI job runs on schedule
  with `PROFILE=load`).
- **AC4.** Dev compose gains a `pushgateway` service and
  `prometheus-dev.yml` a scrape job; port is `UPCP_PORT_PUSHGATEWAY`
  (default 39098) and disjoint from test 39092 — contract test in
  `tests/quality_gate/test_perf_metrics_contract.py`.
- **AC5.** Dashboard `observability/grafana/dashboards/dev/perf-trends.json`
  referenced by a dev-only provider; a contract test asserts every queried
  metric is emitted by the push body builder; live audit proves emission
  (Prometheus query + headless panel pass).
- **AC6.** Agent assets exist — `.qwen/skills/perf-review/SKILL.md`,
  `docs/templates/PERF-ASSESSMENT-template.md`, `scripts/perf_review.py`
  (`gate|prepare|publish`), `docs/ops/perf-review-agent.md`; `prepare` and
  `publish` tested against mocked HTTP; cursor semantics per R8–R10.
- **AC7.** Docs updated: `docs/testing/performance-baselines.md` (TASK-0163
  closure), `docs/ops/ci-quality-gates.md`, `docs/ops/grafana-dashboards.md`,
  `docs/INDEX.md`, `PROJECT_STATUS.md`.
- **AC8.** `docs/ops/gitlab-tooling.md` exists and is linked from
  `docs/INDEX.md`.

## 8. Testing and verification

- **Test matrix (AC ↔ level):** see DESIGN-0035 §4.1 — every AC mapped to
  unit / contract / CI-check / live verification; no gaps.
- **Red evidence:** `tests/quality_gate/test_perf_verdict.py`,
  `test_ci_perf_verdict_contract.py`, `test_perf_metrics_contract.py`,
  `tests/quality_gate/test_perf_review_scripts.py` — all red before
  implementation (module/job/dashboard absent).
- **Commands:**
  `.venv/bin/python -m pytest tests/quality_gate -q`;
  `python tests/performance/verdict.py --results <fixture> ...`;
  `curl "$PROM/api/v1/query?query=upcp_perf_p95_ms"`;
  headless Grafana pass over `/d/upcp-perf-trends?kiosk`;
  `python scripts/perf_review.py gate` (prints nothing when idle).
- **Observability:** verdict carries `commit_sha`, `pipeline_id`, profile and
  reference kind; metrics `upcp_perf_*`; structured one-line logs
  (`event=perf_verdict verdict=… pipeline=…`).

## 9. Practices

- Consult `docs/ops/gitlab-tooling.md` before inventing a new integration.
- Verdict policy stays **advisory**; promotion to a gate requires a recorded
  calibration decision (trigger: 20 develop verdicts or 3 weeks of data).
- Journal issue is the durable perf record; MR notes are per-merge context.
- Docs update in the same MR as code (`docs/ops/ci-quality-gates.md`).

## 10. Token economy and efficiency

Local preprocessing produces a bounded input pack (verdict JSON + ≤10 deltas
+ merged-MR titles + diffstat), one model call per pipeline on a routine
model (AGENTS §9), template-bounded output ≤120 lines. History capped at 5
entries. The skill loads templates by reference, not inline. No model calls
when the gate finds nothing new (R9).

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Laptop noise makes verdicts flappy | Misleading regressions | Repeats + median + MAD guard; advisory policy; calibrate on history |
| Gate container cannot reach dev pushgateway | Missing time series | Best-effort push + warning; verdict artifacts remain source of truth; verification step in TASK-0215 |
| `jobs/artifacts` unavailable with `CI_JOB_TOKEN` | No rolling reference | Fallback to committed baseline + `insufficient_data`; verified in TASK-0214; no new secret |
| qwen serve daemon down | No narrative for a window | Cursor is stateful; next run processes the backlog (bounded by N pipelines) |
| Token leaked into prompts/logs | Security incident | Token via env only; publish script never echoes headers; review checklist |

## 12. Definition of Done

- [ ] AC1–AC8 satisfied with evidence.
- [ ] Design approved before production code.
- [ ] Tests green (unit/contract) + live verification recorded.
- [ ] Lint/type checks green.
- [ ] Docs, INDEX, PROJECT_STATUS, CHANGELOG updated.
- [ ] No secrets introduced.
- [ ] Multi-factor analysis performed (AGENTS §12).
- [ ] Refactoring decision recorded (design §5).

## 13. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0212 | GitLab tooling inventory (`docs/ops/gitlab-tooling.md`) | — |
| TASK-0213 | Verdict engine + `verdict` profile + repeat aggregation | — |
| TASK-0214 | CI `perf:verdict` job + history carry-forward + nightly load path | TASK-0213 |
| TASK-0215 | Pushgateway in dev contour + push step + port contract | TASK-0213, TASK-0214 |
| TASK-0216 | Grafana «Perf Trends» dashboard (dev provider) + emission audit | TASK-0215 |
| TASK-0217 | LLM agent: skill, template, `scripts/perf_review.py`, scheduled task, publication | TASK-0214 |
| TASK-0218 | Docs/baselines sync (closes TASK-0163) | TASK-0213 … TASK-0217 |

## Design gate

- Level: feature
- Design: `design/DESIGN-0035-quality-gate-perf-assessment.md`
- Red evidence: `tests/quality_gate/test_perf_verdict.py` — collection error
  (`tests.performance.verdict` absent); contract tests fail on absent job,
  port, dashboard, scripts
- Open questions: 0
- Review: Dmitry 2026-11-13 — review packet submitted (draft MR !153)
- Approved: Dmitry 2026-11-13 — "Подтверждаю."
- Approved scope: AC1–AC8, D1–D10, TASK-0212…TASK-0218
- Reopen: material change → `REOPENED` + new approval
