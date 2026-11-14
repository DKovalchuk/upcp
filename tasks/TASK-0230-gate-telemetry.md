# TASK-0230 — Gate telemetry: `upcp_gate_*`, «Quality Gate» dashboard, `GateRedTwice`

**Spec:** `specs/SPEC-0037-quality-gate-hardening.md` (R5–R6, AC7–AC9)
**Design:** `design/DESIGN-0037-quality-gate-hardening.md` (§2.2, D6–D7)
**Status:** design (awaiting approval)
**Level:** feature (new capability, CI + observability, 5 files)
**Branch:** `feature/TASK-0230-gate-telemetry`
**Created:** 2026-11-14

## Goal

Make the gate observable as a system, not just as an artifact: duration, RC per
suite, suites ok/missing and a red flag per develop gate, pushed to the existing
dev pushgateway, rendered in a «Quality Gate» dashboard, with a
`GateRedTwice` alert rule for two consecutive red gates.

## Non-goals

- Changing gate pass/fail policy or suite composition.
- A new metrics service, exporter, or notifier.
- Alert delivery by Telegram/e-mail (GitLab already notifies on a failed
  develop pipeline; delivery is a separate decision).
- Per-test timings; suite granularity only.

## Design

- **Current state (verified 2026-11-14):** `quality:gate` writes
  `quality-report.json` (`upcp-quality-report/v1`: `suites.performance|chaos|
  security`, each with `status`, `summary`, `passed`) and exits with the max
  RC. Nothing is pushed. `observability/prometheus-dev.yml` already evaluates
  `alerts.yml` and scrapes the pushgateway (`honor_labels`), and the dev
  Grafana provider mounts `dashboards/dev/`. `perf:verdict` shows the push
  pattern to reuse (`push_metrics`, jobs API not needed).
- **Target:**
  - `tests/quality_gate/gate_metrics.py` (new, ~90 lines):
    `build_gauges(report, rcs, duration)` → `[(name, labels, value), …]`;
    `push(gauges, url, job="upcp_gate")` → best-effort, `event=gate_metrics
    published|skipped reason=…`, exit 0 always. Metrics:
    `upcp_gate_red{profile}`, `upcp_gate_duration_seconds{profile}`,
    `upcp_gate_rc{profile,suite}`, `upcp_gate_suites_ok{profile}`,
    `upcp_gate_suites_missing{profile}`, `upcp_gate_timestamp_seconds{profile}`.
  - `.gitlab-ci.yml`: after the RC line in `quality:gate`,
    `python tests/quality_gate/gate_metrics.py --report quality-report.json
    --profile "$QUALITY_PROFILE" --duration "$SECONDS" --rc-e2e … --push-url
    "${PERF_PUSH_URL:-}"`; the job must not fail if the push fails.
  - `observability/grafana/dashboards/dev/quality-gate.json`: red stat, duration
    trend, RC per suite (table/timeseries), suites missing; `${datasource}`
    variable, `or vector(0)` where needed.
  - `observability/prometheus/alerts.yml`: `GateRedTwice`
    (`max_over_time(upcp_gate_red[2h]) == 1 and count_over_time(upcp_gate_red[2h]
    >= 1) >= 2`, `for: 1m`, `severity: warning`).
- **Files/symbols:** new `gate_metrics.py`; `.gitlab-ci.yml` (gate step +
  `PERF_PUSH_URL` already set for the job? add it to `quality:gate` vars);
  dashboard JSON; `alerts.yml`; `docs/ops/ci-quality-gates.md` §8/§9;
  `docs/ops/grafana-dashboards.md`; `CHANGELOG.md`.
- **Risks:** the push URL is absent in MR tier → skip (same rule); the gate RC
  already reflects failures, so telemetry must never alter it; the dashboard
  must not pin a datasource UID (repo rule).

## Acceptance Criteria

- [ ] **AC1** `gate_metrics.py` builds the six gauges from a fixture
  `quality-report.json` + RCs; values match the fixture.
- [ ] **AC2** Without `--push-url` (or on a connection error) it prints
  `event=gate_metrics skipped` and exits 0.
- [ ] **AC3** `quality:gate` calls it after the RC computation and before
  `exit $GATE`; the call cannot change the exit code.
- [ ] **AC4** Dashboard JSON is valid, lives in the dev provider, resolves the
  datasource via `${datasource}`, and renders red/duration/RC.
- [ ] **AC5** `alerts.yml` parses and contains `GateRedTwice`; a single red
  sample does not fire, two do (unit-tested expression logic or fixture).
- [ ] **AC6** Docs: how to read the dashboard, metric names, why delivery is
  out of scope.
- [ ] **AC7** `tests/quality_gate` green; ruff clean.

## Tests (red first)

`tests/quality_gate/test_gate_metrics.py`:

- T1 fixture report → six gauges with expected labels/values.
- T2 `rc` map: a failing suite ⇒ `upcp_gate_red=1`; all zero ⇒ `0`.
- T3 no push URL ⇒ `skipped`, exit 0, no HTTP call.
- T4 push 500/timeout ⇒ `failed`, exit 0.
- T5 push body format: `upcp_gate_rc{profile="quick",suite="chaos"} 0`.
- T6 alert expression: parse `alerts.yml`, assert name/expr/for/severity.

`tests/quality_gate/test_grafana_gate_dashboard.py`: valid JSON, uid, folder
provider file references `dashboards/dev`, `${datasource}` present, no pinned
UIDs.

## Verification

```bash
python -m pytest tests/quality_gate -q --no-cov -o pythonpath=
python tests/quality_gate/gate_metrics.py --report <fixture> --profile quick \
  --duration 420 --rc-e2e 0 --rc-chaos 0 --rc-sec 0 --rc-perf 0 --push-url ""
```

Live: the next develop gate pushes `upcp_gate_*`; Prometheus shows
`upcp_gate_red{profile="quick"}`; the dashboard appears in `UPCP Dev`.

## Design gate

Approved: — (only Dmitry)
