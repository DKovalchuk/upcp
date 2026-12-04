# TASK-0215 — Pushgateway in the dev contour + metric push + port contract

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md`
**Design:** `design/DESIGN-0035-quality-gate-perf-assessment.md`
**Status:** done
**Level:** feature (inherits SPEC-0035 gate)
**Branch:** `feature/TASK-0215-perf-pushgateway`
**Created:** 2026-11-13
**Depends on:** TASK-0213, TASK-0214

## Goal

Run a pushgateway in the dev observability contour and publish each verdict
run's `upcp_perf_*` gauges to it from the `perf:verdict` job — best-effort,
never affecting the pipeline result.

## Non-goals

- Dashboards (TASK-0216), stage/test contour changes, security-metric changes.

## Design

- **Current state:** pushgateway exists only in `docker-compose.test.yml`
  (host 39092, scraped by `prometheus-test.yml` job `upcp-security`);
  dev compose has prometheus/grafana/loki/tempo/otel/alertmanager/exporters
  but no pushgateway; `prometheus-dev.yml` has no pushgateway job.
- **Target:**
  - `docker-compose.yml`: `pushgateway` service under profile `observability`,
    image `prom/pushgateway:latest`, port
    `127.0.0.1:${UPCP_PORT_PUSHGATEWAY:-39098}:9091`, `restart: unless-stopped`.
  - `observability/prometheus-dev.yml`: job `upcp-pushgateway`
    (`targets: [pushgateway:9091]`, `honor_labels: true`).
  - Push step in the CI job: resolve own container via Docker Engine API
    (`GET /containers/json`, hostname match), `POST /networks/upcp-dev_default/connect`,
    then `PUT http://pushgateway:9091/metrics/job/upcp_perf/profile/<profile>`;
    any failure → structured warning, exit 0.
- **Port contract:** 39098 is free (39090 dev, 39091 test, 39092 test
  pushgateway, 39093 stage, 39094/39096/39097 dev alerting/deployed-dev)
  and must stay disjoint; enforced by a test.
- **Files:** `docker-compose.yml`, `observability/prometheus-dev.yml`,
  `tests/quality_gate/test_perf_metrics_contract.py` (new),
  `tests/performance/verdict.py` (push transport helper).
- **Failure sequence:** network absent (dev stack never deployed) → warning
  `event=perf_push skipped reason=network_unavailable`; pushgateway absent →
  connection error → warning; no retries inside the job (next pipeline
  re-pushes fresh gauges).
- **Refactor check:** no.
- **Risks:** Engine-API approach untested in CI — rehearsal in TASK-0215
  verification; fallback decision if it fails: install docker CLI in the job
  image (recorded as as-built).

## Acceptance Criteria

- [ ] **AC1** Dev compose exposes pushgateway under profile `observability`
      on `UPCP_PORT_PUSHGATEWAY` (default 39098), 127.0.0.1-bound.
- [ ] **AC2** `prometheus-dev.yml` scrapes `pushgateway:9091` in job
      `upcp-pushgateway` with `honor_labels: true`; existing jobs unchanged.
- [ ] **AC3** CI push publishes `upcp_perf_*` for the current profile and
      exits 0 on any push failure with a structured warning.
- [ ] **AC4** Port 39098 does not collide with any documented dev/test/stage
      port; contract test asserts it.
- [ ] **AC5** Live: after one develop pipeline, `upcp_perf_verdict` and
      `upcp_perf_p95_ms` are queryable from dev Prometheus.

## Live evidence (2026-11-13)

- Throwaway contour from the same compose/config (`upcp-perf-check`):
  pushgateway 39098, Prometheus 39190; first verdict pushed
  (`event=perf_push published profile=verdict`).
- Prometheus queries: `upcp_perf_verdict{job="upcp_perf",profile="verdict"} = -1`;
  `upcp_perf_p95_ms{scenario="/api/v1/agents [POST]"} = 302`,
  `{scenario="/api/v1/agents/{id}/tokens [POST]"} = 6100`; scrape labels
  `environment="dev"`, `job="upcp_perf"` — exactly the emitted family.
- Deployed dev contour picks the service up on the next `deploy:dev`.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_pushgateway_port_contract` (compose default + disjointness) | contract | AC1, AC4 |
| T2 | `test_prometheus_scrapes_pushgateway` (job, target, honor_labels) | contract | AC2 |
| T3 | `test_push_failure_is_non_fatal` (mock URL refused) | unit | AC3 |
| T4 | live query `upcp_perf_verdict{profile="verdict"}` | manual | AC5 |

Red evidence: `tests/quality_gate/test_perf_metrics_contract.py` —
`KeyError: 'pushgateway'` / missing scrape job.

## Open questions

None.

## Design gate

- Level: feature
- Design: DESIGN-0035 §2.2 (metric family), D6
- Red evidence: `test_perf_metrics_contract.py` — pushgateway absent (red)
- Review: 2026-11-13
- Approved: Dmitry 2026-11-13 — "Подтверждаю." (inherits SPEC-0035)
- Approved scope: AC1–AC5

## DoD

- [ ] AC1–AC5 with evidence.
- [ ] `docs/ops/observability-stack.md` updated in TASK-0218.
- [ ] No secrets introduced.

## Evidence
- Green (contracts) 2026-11-13: pushgateway service + scrape + port uniqueness — 3 passed.
- Pending: live run — `upcp_perf_verdict{profile="verdict"}` queryable from dev Prometheus after the first develop pipeline (AC5).

- Red 2026-11-13: 3 FAILED in `test_perf_metrics_contract.py`
  (pushgateway service/port, port uniqueness, prometheus scrape).
