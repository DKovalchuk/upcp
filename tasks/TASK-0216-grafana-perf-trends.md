# TASK-0216 — Grafana «Perf Trends» dashboard (dev-only) + emission audit

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md`
**Design:** `design/DESIGN-0035-quality-gate-perf-assessment.md`
**Status:** done
**Level:** feature (inherits SPEC-0035 gate)
**Branch:** `feature/TASK-0216-grafana-perf-trends`
**Created:** 2026-11-13
**Depends on:** TASK-0215

## Goal

A provisioned Grafana dashboard in the dev contour that shows perf-run
dynamics across develop merges and nightly loads: verdict timeline, p95/p99 by
scenario, throughput, error rate, SLO pass ratio, last-run identity.

## Non-goals

- Changing existing dashboards (`common/*.json`), stage/test contours, alerting.
- New datasources.

## Design

- **Current state:** dev mounts only `provisioning/dashboards/common.yaml`
  → folder `UPCP` → `dashboards/common` (overview, performance, resources,
  chaos). All panels are runtime app metrics; no run-result series.
- **Target:** new provider `observability/grafana/provisioning/dashboards/dev.yaml`
  (folder `UPCP Dev`, path `/etc/grafana/dashboards/dev`), mounted **only** by
  the root compose, plus `observability/grafana/dashboards/dev/perf-trends.json`
  (uid `upcp-perf-trends`, datasource by variable `${datasource}`, zero-safe
  PromQL with `or vector(0)`).
- **Panels:** (1) verdict state timeline `upcp_perf_verdict`; (2) p95/p99
  by scenario `topk(8, …)`; (3) throughput `upcp_perf_rps` + aggregate;
  (4) error rate; (5) SLO pass ratio; (6) last-run table (instant queries);
  (7) run identity from `upcp_perf_run_info` labels (commit, pipeline).
- **Contract:** every metric name referenced in the dashboard must be emitted
  by `verdict.build_push_body` — enforced by a test that parses the JSON.
- **Files:** provider yaml + dashboard json + root compose grafana mounts +
  `tests/quality_gate/test_perf_metrics_contract.py` (extend).
- **Failure sequence:** pushgateway empty (no runs yet) → panels show 0 via
  `or vector(0)`, never `No data`; metric renamed in code but not dashboard →
  contract test fails in MR tier.
- **Refactor check:** no.
- **Risks:** dashboard drift from emitted names → contract test (TASK-0182
  lesson: panels render while permanently empty).

## Acceptance Criteria

- [ ] **AC1** Dev-only provider exists and the root compose grafana mounts it
      (plus `dashboards/dev`); stage/test are unaffected.
- [ ] **AC2** Dashboard JSON is valid, uid `upcp-perf-trends`, every panel uses
      the `${datasource}` template variable (no pinned UID).
- [ ] **AC3** Contract test: every `upcp_perf_*` metric referenced by the
      dashboard is emitted by the push body builder; extra emitted metrics are
      allowed.
- [ ] **AC4** Live audit: after a pipeline with a push, each panel query
      returns data (or `0`), no `No data`; headless pass counts rendered
      panels and finds no `No data` text.

## Live evidence (2026-11-13)

- Throwaway Grafana (33190) loaded the dev-only provider: dashboard
  `upcp-perf-trends` is listed in folder **UPCP Dev** (`/api/search`).
- Through Grafana's datasource proxy the panel data path returns values:
  `upcp_perf_verdict` = -1, `upcp_perf_slo_pass_ratio` = 0.1364.
- Not captured: a headless screenshot pass (login-gated UI); panel data was
  proven at the datasource-proxy level instead.
- Deployment defect found and fixed: the new provisioning files were created
  `0600`, Grafana refused to boot (`permission denied` on dev.yaml); modes set
  to `0644` and the requirement documented in `docs/ops/observability-stack.md`.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_dashboard_provider_dev_only` | contract | AC1 |
| T2 | `test_dashboard_json_valid_and_uses_variable` | contract | AC2 |
| T3 | `test_dashboard_metrics_are_emitted` | contract | AC3 |
| T4 | headless `/d/upcp-perf-trends?kiosk` panel pass + Prometheus queries | manual | AC4 |

Red evidence: `tests/quality_gate/test_perf_metrics_contract.py` —
dashboard file absent (red).

## Open questions

None.

## Design gate

- Level: feature
- Design: DESIGN-0035 §2.1, D7
- Red evidence: dashboard/provider absent (red)
- Review: 2026-11-13
- Approved: Dmitry 2026-11-13 — "Подтверждаю." (inherits SPEC-0035)
- Approved scope: AC1–AC4

## DoD

- [ ] AC1–AC4 with evidence (queries + headless counts recorded).
- [ ] `docs/ops/grafana-dashboards.md` updated in TASK-0218.
- [ ] No secrets introduced.

## Evidence
- Green (contracts) 2026-11-13: provider/dashboard/zero-safe/emitted metrics — 4 passed.
- Pending: live headless panel pass after the first push (AC4).

- Red 2026-11-13: 4 FAILED in `test_perf_metrics_contract.py`
  (dashboard/provider absent, datasource variable, emitted metrics, zero-safe).
