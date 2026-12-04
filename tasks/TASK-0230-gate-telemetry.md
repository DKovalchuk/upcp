# TASK-0230 — Gate telemetry: `upcp_gate_*` and `GateRedTwice`

**Spec:** `specs/SPEC-0037-quality-gate-hardening.md` (R5–R6, AC7–AC9)
**Design:** `design/DESIGN-0037-quality-gate-hardening.md` (§2.2, D6–D7, D10–D12)
**Status:** reopened — dashboard moved to TASK-0231 (MR axis); metrics + rule approved
**Level:** standard (CI telemetry, 4 files)
**Branch:** `feature/TASK-0230-gate-telemetry`
**Created:** 2026-11-14

## Goal

Make the gate observable as a system, not just as an artifact: duration, RC per
suite, suites ok/missing and a red flag per develop gate, pushed to the existing
dev pushgateway, plus a `GateRedTwice` alert rule for two consecutive red
gates. Charts are **not** part of this task — TASK-0231 builds them on the MR
axis.

## Non-goals

- Changing gate pass/fail policy or suite composition.
- A new metrics service, exporter, or notifier.
- Alert delivery by Telegram/e-mail (GitLab already notifies on a failed
  develop pipeline; delivery is a separate decision).
- Per-test timings; suite granularity only.
- Grafana dashboards — TASK-0231 (MR axis, raw time row).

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
  - `observability/prometheus/alerts.yml`: `GateRedTwice`
    (`max_over_time(upcp_gate_red[2h]) == 1 and count_over_time(upcp_gate_red[2h]
    >= 1) >= 2`, `for: 1m`, `severity: warning`).
- **Files/symbols:** new `gate_metrics.py`; `.gitlab-ci.yml` (gate step +
  `PERF_PUSH_URL` added to `quality:gate` vars); `alerts.yml`;
  `docs/ops/ci-quality-gates.md` §8/§9; `CHANGELOG.md`.
- **Risks:** the push URL is absent in MR tier → skip (same rule); the gate RC
  already reflects failures, so telemetry must never alter it.

## Acceptance Criteria

- [ ] **AC1** `gate_metrics.py` builds the six gauges from a fixture
  `quality-report.json` + RCs; values match the fixture.
- [ ] **AC2** Without `--push-url` (or on a connection error) it prints
  `event=gate_metrics skipped` and exits 0.
- [ ] **AC3** `quality:gate` calls it after the RC computation and before
  `exit $GATE`; the call cannot change the exit code.
- [ ] **AC4** ~~Dashboard JSON is valid, lives in the dev provider, resolves the
  datasource via `${datasource}`, and renders red/duration/RC.~~ Retired
  2026-11-14 — moved to TASK-0231 (MR axis).
- [ ] **AC5** `alerts.yml` parses and contains `GateRedTwice`; a single red
  sample does not fire, two do (unit-tested expression logic or fixture).
- [ ] **AC6** Docs: metric names, how they are read, why delivery and charts are
  out of scope (chart contract lives in TASK-0231).
- [ ] **AC7** `tests/quality_gate` green; ruff clean.

## Tests (red first)

`tests/quality_gate/test_gate_metrics.py`:

- T1 fixture report → six gauges with expected labels/values.
- T2 `rc` map: a failing suite ⇒ `upcp_gate_red=1`; all zero ⇒ `0`.
- T3 no push URL ⇒ `skipped`, exit 0, no HTTP call.
- T4 push 500/timeout ⇒ `failed`, exit 0.
- T5 push body format: `upcp_gate_rc{profile="quick",suite="chaos"} 0`.
- T6 alert expression: parse `alerts.yml`, assert name/expr/for/severity.

Dashboard tests live in TASK-0231 (`test_grafana_mr_axis.py`).

## Verification

```bash
python -m pytest tests/quality_gate -q --no-cov -o pythonpath=
python tests/quality_gate/gate_metrics.py --report <fixture> --profile quick \
  --duration 420 --rc-e2e 0 --rc-chaos 0 --rc-sec 0 --rc-perf 0 --push-url ""
```

Live: the next develop gate pushes `upcp_gate_*`; Prometheus shows
`upcp_gate_red{profile="quick"}`; charts are verified in TASK-0231.

## Design gate

Approved: Dmitry 2026-11-14 — "Утверждаю все, но у меня есть замечание по
графикам в Графана." (metrics + alert rule)

REOPENED 2026-11-14 — dashboard scope moved to TASK-0231 (MR axis).

Re-approved: Dmitry 2026-11-14 — "я утверждаю рекомендуемый тобой вариант."
(metrics + GateRedTwice; charts in TASK-0231)
