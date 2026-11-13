# DESIGN-0035 — Quality gate performance assessment

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md`
**Level:** feature
**Status:** review
**Owner:** Dmitry
**Approved:** Dmitry 2026-11-13 — "Подтверждаю."

> Contracts and decisions only; no future implementation code.

## 1. Current state

### 1.1 Code map (verified 2026-11-13)

| File | Key symbols | Responsibility |
|------|-------------|----------------|
| `tests/performance/runner.py` | `run_profile`, `run_locust`, `load_profile` | Runs one scenario list per profile; post-run analysis uses only the **last** `*_stats.csv` |
| `tests/performance/analyzer.py` | `ScenarioResult`, `SLOCheck`, `Regression`, `parse_locust_csv`, `check_slo`, `compare_with_baseline`, `save_baseline`, `generate_report`, `append_to_trend` | Stats parsing, SLO checks, baseline compare (20% flat threshold), trend JSON |
| `tests/performance/config/profiles.yaml` | `profiles.*` | users/spawn_rate/run_time/scenarios/slos; no repeats |
| `tests/performance/config/sli_slo.yaml` | `regression.*` | `latency_increase_pct: 20`, `throughput_drop_pct: 15`, `error_rate_increase_pct: 50` |
| `tests/quality_gate/aggregate.py` | `_load_performance`, `build_report`, `main` | Aggregates suites into `quality-report.{md,json}`; perf regressions are “informational only” |
| `tests/quality_gate/markdown_report.py` | `render_markdown` | Report rendering |
| `tests/security/runner.py` | `build_push_body`, `push_metrics`, `DEFAULT_PUSHGATEWAY_URL` | Reference pushgateway pattern (text exposition, `PUT`, best-effort) |
| `.gitlab-ci.yml` | `quality:gate` | Ephemeral stack; `RC_PERF` joins the gate only on `quick`; teardown-before-up contract |
| `docker-compose.yml` | `prometheus`, `grafana`, … (profile `observability`) | Dev contour: 39090/33000/3100/3200/4317-4318/39094; **no pushgateway** |
| `observability/prometheus-dev.yml` | `scrape_configs` | `upcp-app`, `upcp-otel`, `upcp-postgres`, `upcp-redis`, `prometheus` — no pushgateway job |
| `observability/grafana/provisioning/dashboards/common.yaml` | provider `UPCP` | Mounts `dashboards/common` into dev/stage/test; dev compose mounts only this provider |
| `observability/grafana/dashboards/common/*.json` | overview, performance, resources, chaos | Runtime metrics only |

### 1.2 Flow in plain language

`quality:gate` builds an ephemeral stack, seeds it, runs e2e/chaos/security/perf
(one Locust profile), aggregates everything into `quality-report.*`, tears the
stack down, and exits with the max suite RC (perf only on `quick`). Perf numbers
live in the 30-day artifact and, when someone runs the runner manually, in
`results/trend_history.json`.

### 1.3 Data and external calls

Locust CSVs → `results/*.csv` (gitignored); `baseline.json` /
`trend_history.json` (git, stale); GitLab artifacts (30 days); Prometheus dev
scrapes app metrics only.

### 1.4 Existing tests

`tests/quality_gate/test_aggregate.py` (fixtures for the three suite formats,
mtime-based recency), `markdown_report` tests, CI YAML contract tests for gate
ordering. No tests for perf history/verdict, no dashboards tests.

### 1.5 Relevant smells

- `analyzer.py` is 407 lines (over the 300-line guidance) with mixed
  concerns (parse/SLO/baseline/trend/report) → contain growth in a **new**
  module, do not extend it.
- `compare_with_baseline` uses one flat 20% threshold and compares
  single-run noise against a stale baseline.
- pushgateway exists only in the test contour; dev/stage have none.
- `runner.py` post-run analysis reads only `csv_files[-1]` — repeats would be
  silently dropped.

## 2. Target design

### 2.1 Components and responsibilities

| Component | Change | Responsibility |
|-----------|--------|----------------|
| `tests/performance/verdict.py` (new) | add | Repeat aggregation, history carry-forward, reference/noise logic, verdict JSON/MD, push body, CLI |
| `tests/performance/runner.py` | extend | `repeats` support in `run_profile` (CSV name includes repeat index) |
| `tests/performance/config/profiles.yaml` | extend | `verdict` profile (`users: 20`, `run_time: 45s`, `repeats: 3`, mixed scenario) |
| `.gitlab-ci.yml` | add job | `perf:verdict` — `needs: quality:gate` (artifacts), rules develop/schedule, `allow_failure: true`, 90-day artifacts |
| `docker-compose.yml` | add service | `pushgateway` under profile `observability`, `UPCP_PORT_PUSHGATEWAY` default **39098** |
| `observability/prometheus-dev.yml` | extend | scrape job `upcp-pushgateway` (`pushgateway:9091`, `honor_labels: true`) |
| `observability/grafana/provisioning/dashboards/dev.yaml` (new) | add | Dev-only provider, folder `UPCP Dev`, path `/etc/grafana/dashboards/dev` |
| `observability/grafana/dashboards/dev/perf-trends.json` (new) | add | Time series for run results |
| `scripts/perf_review.py` (new) | add | Agent projection/publish CLI (`gate`, `prepare`, `publish`) |
| `.qwen/skills/perf-review/SKILL.md` (new) | add | Agent instructions, template references, safety rules |
| `docs/templates/PERF-ASSESSMENT-template.md` (new) | add | Bounded narrative format |
| `docs/ops/perf-review-agent.md` (new) | add | How the durable scheduled task is configured/operated |
| `docs/testing/performance-baselines.md` (new) | add | SLI/SLO/budget table + reproduction (closes TASK-0163) |

### 2.2 Interfaces and contracts

**Verdict artifact** `perf-verdict.json` (schema `upcp-perf-verdict/v1`):

```json
{"schema":"upcp-perf-verdict/v1","generated_at":"…Z","profile":"verdict",
 "verdict":"regressed|neutral|improved|insufficient_data",
 "reference":{"kind":"rolling_median|baseline|none","samples":3},
 "meta":{"commit_sha":"…","pipeline_id":510,"pipeline_url":"…","pipeline_source":"push"},
 "aggregate":{"p95_ms":1,"p99_ms":1,"rps":1,"error_rate_pct":0},
 "deltas":[{"scenario":"GET /api/v1/projects","metric":"p95_ms","reference":500,
            "current":620,"change_pct":24.0,"status":"regressed|improved|unchanged"}],
 "thresholds":{"p95_pct":20,"p99_pct":20,"rps_pct":15,"error_pct":50,"noise_mad_multiplier":2},
 "history":{"available":true,"entries_used":3},"gate_policy":"advisory"}
```

**History artifact** `perf-history.json` (schema `upcp-perf-history/v1`):
`{"schema":…,"limit":5,"entries":[{"profile","timestamp","commit_sha","pipeline_id","results":{<scenario>:{"p50_ms","p95_ms","p99_ms","rps","error_rate_pct","total_requests"}}}]}`
— newest last, trimmed to `limit`; profiles are isolated series.

**CLI** `python tests/performance/verdict.py`:
`--results <dir> --profile <verdict|load> [--history-in <json>] --history-out <json>
[--baseline <json>] --out-dir <dir> [--commit-sha] [--pipeline-id]
[--pipeline-url] [--push-url <base>]`.
Exit `0` = artifacts written (any verdict); exit `2` = malformed input/internal
error, no partial artifacts.

**Metric family** (text exposition, group `job/upcp_perf/profile/<profile>`):
`upcp_perf_p95_ms|p99_ms|rps|error_rate_pct{scenario=…}`,
`upcp_perf_requests_total`, `upcp_perf_slo_pass_ratio`,
`upcp_perf_verdict` (`1|0|-1`), `upcp_perf_run_info{commit_sha,pipeline_id}` = 1,
`upcp_perf_timestamp_seconds`. Label values escaped (`\`, `"`, newline).

**CI job contract:** `perf:verdict` with `needs: [{job: quality:gate,
artifacts: true}]`, rules `$CI_PIPELINE_SOURCE == "schedule"` → `PROFILE=load`,
`$CI_COMMIT_BRANCH == "develop"` → `PROFILE=verdict`; artifacts
`perf-verdict.{json,md}`, `perf-history.json`, `when: always`, 90 days;
`allow_failure: true` and never part of the gate RC expression.

**Agent CLI** `python scripts/perf_review.py`:
- `gate --state <json>` → prints one `due: N pipeline(s)` line (exit 0) only
  when unprocessed verdict artifacts exist; silent otherwise;
- `prepare --state <json> --out <dir>` → `pipeline-<id>.json` (bounded input
  pack) + `pipeline-<id>.prompt.md`;
- `publish --pipeline <id> --text <md> [--dry-run]` → journal-issue note +
  one note per merged MR, advances state per target; exit 2 on total failure.
Env only: `GITLAB_TOKEN`, `GITLAB_URL`, `GITLAB_PROJECT_ID`. State schema
`upcp-perf-review-state/v1` (`journal_issue_iid`, `last_pipeline_id`,
`processed[]`).

### 2.3 Data model and migrations

None (no DB). Artifact schemas above are versioned; extra fields are additive.

### 2.4 Main and failure sequences

1. Gate finishes → artifacts downloaded into `perf:verdict` via `needs`.
2. Job fetches the newest successful `perf-history.json` on the branch via
   `GET /projects/:id/jobs/artifacts/:ref/raw/:file?job=perf:verdict`
   (`JOB-TOKEN: $CI_JOB_TOKEN`); failure → `reference.kind=baseline|none`.
3. `verdict.py` aggregates repeats (median per scenario), builds reference
   (median of ≤5 history entries), applies thresholds + MAD guard, writes
   artifacts.
4. Push step: Engine-API `POST /networks/upcp-dev_default/connect` for the
   own container (hostname match), then `PUT` metrics; any failure logs a
   warning, exit stays 0.
5. Agent gate (durable task) fires when new artifacts exist → `prepare` →
   one model call → `publish` → state advanced. Publish failure leaves the
   pipeline unprocessed (retry next fire).

Failure paths: missing CSV → exit 2 (no artifacts); history unavailable →
baseline/none; push unreachable → warning; model returns garbage → publish
validated against template headings → refusal, no notes posted; GitLab 4xx/5xx
on one target → that target retried next run; token invalid → exit 2, gate
prints a diagnostic (no silent loop).

### 2.5 Config, security, observability

Config: `UPCP_PORT_PUSHGATEWAY` (39098), `PUSHGATEWAY_URL`, `QUALITY_PROFILE`
(reused), `PERF_VERDICT_HISTORY_URL` (default derived from CI vars).
Security: no new CI secret for the verdict job (job token only; PAT for the
agent lives in the daemon env, never in the repo); publish logs request
metadata without headers; no CI variable values are ever fetched or printed.
Observability: one structured stdout line per verdict
(`event=perf_verdict verdict=… profile=… pipeline=… regressions=N`), metrics
above, dashboard panels zero-safe (`or vector(0)`).

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | Verdict computed in a separate `perf:verdict` job, not inside `quality:gate` | Rerun without the stack; gate stays a suite runner; job is cheap (<1 min) |
| D2 | Reference = median of last ≤5 history entries for the profile, baseline fallback | Rolling reference absorbs app evolution and hardware drift; baseline alone is stale |
| D3 | Noise guard = `max(threshold, 2×MAD%)`, strict `>` | Kills flapping on laptop hardware; deterministic and testable |
| D4 | Verdict profile = 20 users, 45 s, **3 repeats**, median per scenario | Cheap (~2.5 min) while giving a median; nightly load keeps 1 long run, same summarization |
| D5 | History travels inside the job artifact (carry-forward, cap 5) | No bot commits, no branch loops, survives artifact retention; GitLab is up by definition |
| D6 | Push to dev pushgateway via Docker Engine API from the job | No docker CLI install; no host-loopback dependency; mirrors the gate's own container-identity trick |
| D7 | Dashboard in a dev-only provider (`dashboards/dev`) | Stage has no pushgateway → avoids permanent `No data` panels (TASK-0182) |
| D8 | Agent publishes to a rolling journal issue + merged-MR notes | Durable, discussable, discoverable; per-merge context where the feature entered |
| D9 | Numbers are produced only by `verdict.py`; the model writes prose only | Reproducibility; hallucinations cannot alter metrics |
| D10 | Advisory policy, no gate participation | Noise uncalibrated; promotion requires a recorded calibration decision (SPEC §9) |

### Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| LLM inside CI | Extra secret and external API inside a hard pipeline; non-deterministic gate |
| Commit history to git from CI | Bot push loops, branch protection friction, race with batch merges |
| Prometheus as the verdict reference | Gate must not depend on the monitoring contour; circular for the first run |
| Pushgateway as a host-level container outside compose | Lifecycle invisible to compose; port/volume drift |
| Hard gate on regressions now | Flappy verdicts would block deploys on noise |
| Per-MR perf runs | Cost without stable environment; develop merge is the agreed point |

## 4. Tests

### 4.1 AC ↔ test matrix

| AC | Test | Type | Coverage |
|----|------|------|----------|
| AC1 | `test_perf_verdict.py::test_median_across_repeats`, `::test_rolling_reference`, `::test_noise_guard`, `::test_insufficient_data`, `::test_threshold_boundary`, `::test_malformed_csv_exit2`, `::test_markdown_render`, `::test_push_body_escaping` | unit | positive / negative / boundary |
| AC2 | `test_ci_perf_verdict_contract.py::test_job_contract` | contract (YAML parse) | positive + negative (missing job / missing needs) |
| AC3 | `test_perf_verdict.py::test_verdict_profile_repeats`; CI schedule job runs with `PROFILE=load` | unit + CI | positive |
| AC4 | `test_perf_metrics_contract.py::test_pushgateway_port_contract`, `::test_prometheus_scrapes_pushgateway` | contract | positive + boundary (port disjointness) |
| AC5 | `test_perf_metrics_contract.py::test_dashboard_metrics_are_emitted` | contract | positive; live audit is manual |
| AC6 | `test_perf_review_scripts.py::test_gate_silent_when_idle`, `::test_prepare_pack`, `::test_publish_dry_run`, `::test_publish_partial_failure_keeps_state` | unit (mocked HTTP) | positive / negative |
| AC7 | docs review + `docs/INDEX.md` link check | manual | — |
| AC8 | same as AC7 | manual | — |

### 4.2 Red evidence

Captured 2026-11-13 (`pytest tests/quality_gate ... -q`):

```text
ImportError: cannot import name 'verdict' from 'tests.performance'
  -> ERROR tests/quality_gate/test_perf_verdict.py
ImportError: cannot import name 'perf_review' from 'scripts'
  -> ERROR tests/quality_gate/test_perf_review_scripts.py
FAILED test_ci_perf_verdict_contract.py::test_job_needs_gate_artifacts
FAILED test_ci_perf_verdict_contract.py::test_job_is_advisory
FAILED test_ci_perf_verdict_contract.py::test_job_rules_cover_develop_and_schedule
FAILED test_ci_perf_verdict_contract.py::test_job_retains_verdict_and_history_artifacts
FAILED test_perf_metrics_contract.py::test_dev_pushgateway_service_and_port
FAILED test_perf_metrics_contract.py::test_port_is_unique_across_contours
FAILED test_perf_metrics_contract.py::test_prometheus_dev_scrapes_pushgateway
FAILED test_perf_metrics_contract.py::test_dashboard_and_provider_exist
FAILED test_perf_metrics_contract.py::test_dashboard_uses_datasource_variable_not_pinned_uid
FAILED test_perf_metrics_contract.py::test_dashboard_metrics_are_emitted
FAILED test_perf_metrics_contract.py::test_dashboard_queries_are_zero_safe
11 failed, 1 passed (the pass is the negative assertion "gate RC does not include perf:verdict")
```

### 4.3 Docs-only exception

n/a — behavior change.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---------|------|----------|
| `analyzer.py` > 300 lines | Yes (407, pre-existing) | Do not extend it; new `verdict.py`; separate refactor task only if a third consumer appears (debt, trigger = next perf change) |
| Duplication (third implementation) | No | Reuse `build_push_body` pattern, not code |
| Layer violation | No | Test tooling only |
| Change width > 3 files | Yes (feature) | Expected; tasks split per component |

## 6. Rollout and rollback

1. TASK-0213 engine + tests (no CI change) → 2. TASK-0214 job (`allow_failure`,
observe 3 pipelines) → 3. TASK-0215 pushgateway+push → 4. TASK-0216 dashboard
+ emission audit → 5. TASK-0217 agent → 6. TASK-0218 docs.
Rollback: revert the CI job (one block) → no verdicts; revert compose service
and provider (dev contour) → no time series; artifacts and docs remain valid.

## 7. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0212 | GitLab tooling inventory | — |
| TASK-0213 | Verdict engine, repeats, verdict profile | — |
| TASK-0214 | `perf:verdict` CI job, history fetch, nightly path | TASK-0213 |
| TASK-0215 | Pushgateway dev + push step + port contract | TASK-0213/0214 |
| TASK-0216 | Grafana «Perf Trends» + emission audit | TASK-0215 |
| TASK-0217 | Agent skill/scripts/scheduler/publication | TASK-0214 |
| TASK-0218 | Docs and baselines (TASK-0163) | all |

## 8. Open questions

None.

## 9. Approval log

| Date | Event | Who | Phrase |
|------|-------|-----|--------|
| 2026-11-13 | Review packet submitted (draft MR !153) | agent | — |
| 2026-11-13 | APPROVED | Dmitry | "Подтверждаю." |
