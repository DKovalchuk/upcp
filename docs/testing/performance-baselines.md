# Performance Baselines and Budgets (SPEC-0035, closes TASK-0163)

> Owner: Dmitry | Updated: 2026-11-13 | Policy: **advisory** — numbers are
> tracked, not enforced until a recorded calibration decision (SPEC-0035 §9).

This is the single place where a performance number, its date, and its source
live. A number without a source artifact is not a baseline.

## 1. Measured baselines

| SLI / budget | Value | Date | Source |
|---|---|---|---|
| Mixed-scenario throughput (50 users, 5 min) | **46.7 req/s** | 2026-10-24 | `tests/performance/reports/load_20261024_232349.md` |
| Mixed-scenario requests / failures | 14 003 / 0 (0.00 %) | 2026-10-24 | same report |
| SLO checks met on that run | **2154 / 2154** | 2026-10-24 | `PROJECT_STATUS.md` (TASK-0150 entry) |
| `GET /api/v1/dashboard/stats` p95 | **570 ms** | 2026-10-24 | `tests/performance/results/baseline.json` |
| `GET /api/v1/projects` p95 | **510 ms** | 2026-10-24 | same baseline |
| `GET /api/v1/agent/me` p95 | **620 ms** | 2026-10-24 | same baseline |
| Lighthouse performance score (frontend) | budget **0.8**, measured median **0.88** | 2026-10-25 | `tests/performance/README.md` (Lighthouse section) |
| Root e2e page load | **< 3 s** | TASK-0128 | `tasks/` e2e budget note |
| Availability target | 99.9 % non-5xx | — | `tests/performance/config/sli_slo.yaml` |
| p95 / p99 targets under load | **1 s / 2 s** | — | `tests/performance/config/sli_slo.yaml` |

The `verdict` profile (20 users, 45 s, 3 repeats) has **no baseline yet**: its
first runs report `insufficient_data` and become the reference for the next
merges (rolling median of ≤5 runs per profile).

## 2. Regression criteria

`tests/performance/config/sli_slo.yaml` (read by the verdict engine):

| Metric family | Threshold | Direction |
|---|---|---|
| p95 / p99 latency | +20 % | growth is worse |
| Throughput (rps) | −15 % | drop is worse |
| Error rate | +50 % | growth is worse |

Noise guard (DECIDE D3): a change counts only when
`|Δ| > max(threshold, 2 × MAD)` where MAD is the median absolute deviation of
the same metric across the history window. Exactly-at-threshold is
`unchanged`. The verdict (`improved | neutral | regressed | insufficient_data`)
never blocks a deploy.

## 3. How the numbers are produced

```text
develop pipeline → quality:gate (perf run) → perf:verdict job
  ├─ perf-verdict.json / perf-verdict.md   (artifact, 90 days)
  ├─ perf-history.json                     (carry-forward, ≤5 per profile)
  └─ upcp_perf_* gauges → dev pushgateway → Prometheus(dev) → Grafana
nightly schedule → same job with PROFILE=load (report-only)
```

Artifacts live on the pipeline (`perf:verdict` job); history survives through
its own artifact. GitHub-style “save_baseline” commits are not used anymore:
`results/baseline.json` remains the fallback reference only.

## 4. How to reproduce

Prerequisites: test stack up and seeded (`docker compose -f
docker-compose.test.yml up -d`, `--profile tools run --rm seeder`), locust +
PyYAML installed.

```bash
# per-merge verdict profile (3 repeats, median)
LOCUST_HOST=http://localhost:38084 \
  python tests/performance/runner.py --profile verdict --report

# verdict from the newest run group + history carry-forward
python tests/performance/runner.py --profile verdict --report >/dev/null  # produces CSVs
python tests/performance/verdict.py --results tests/performance/results \
  --profile verdict --out-dir . --history-out perf-history.json \
  --commit-sha "$(git rev-parse HEAD)" --pipeline-id local

# nightly load profile (single 5-minute run, same summarization path)
LOCUST_HOST=http://localhost:38084 \
  python tests/performance/runner.py --profile load --report

# frontend budget
make lighthouse
```

CI: the nightly schedule (id 1, 03:00 Europe/Moscow) runs `quality:gate`
with `QUALITY_PROFILE=full`; `perf:verdict` then produces the load verdict.
On demand: `POST /api/v4/projects/10/pipeline_schedules/1/play`.

### 4.1 Contention oracle (`concurrency` profile, TASK-0232)

The `concurrency` profile answers a different question than latency: *did the
exclusive write hold*. `scenario_concurrency.py::contended_claim_group`
records one group per episode (N concurrent `POST /tasks/{id}/claim` on one
fresh `ready` task + the `/claims` readback) into
`results/concurrency_observations.jsonl`, and
`python tests/performance/runner.py --profile concurrency` judges it with
`tests/performance/concurrency_oracle.py`:

- `clean` — exactly one 2xx per decidable group, refusals are 409/403/422,
  and the post-state names the winner;
- `bug` — two winners, any 5xx under contention, or a 2xx without a persisted
  claim (runner exit code 3);
- `env` — nothing decidable (no groups, all refusals, 401/404/429/timeouts);
  reported loudly, never fails the run.

Artifacts: `results/concurrency-verdict.{json,md}` plus a section in the
markdown report. The profile is **not** part of `quality:gate` (gate profiles
are `verdict` and `load`, SPEC-0035 §6/AC3); enabling it is an owner decision
after calibration (TASK-0232, open question 1).

**Not run in this task:** a live `verdict` profile on the test stack (recorded
for TASK-0218 AC2) — the CI gate requires an idle daemon and is exercised by
the next develop pipeline instead.

## 5. Where to look

| Question | Place |
|---|---|
| What changed for this merge? | `perf:verdict` job → `perf-verdict.md`; a Telegram event report only when the deviation is material |
| Trends over time | Grafana dev → folder **UPCP Dev** → `upcp-perf-trends` (`http://localhost:33000` local, dev contour endpoint otherwise) |
| History window | `perf-history.json` artifact of the newest `perf:verdict` job |
| Gate policy | `docs/ops/ci-quality-gates.md` |
| Agent operations | `docs/ops/perf-review-agent.md` |
| GitLab capabilities | `docs/ops/gitlab-tooling.md` |

`perf-verdict.json` keeps the full run in `scenarios[]` (per-scenario
p50/p95/p99/rps/error_rate/total_requests) plus a `summary` block of counters.
`deltas[]` carries every `regressed` and `improved` entry and at most
`UNCHANGED_LIMIT = 20` unchanged movements (sorted by `|change_pct|` desc);
`no_reference` entries are counted only. The markdown table therefore stays
readable and ends with a footer naming the hidden counts — the numbers
themselves are never dropped, they live in `scenarios[]` and
`perf-history.json`.
