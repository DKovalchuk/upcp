# TASK-0223 — smoke-подмножество контура в `quality:gate`

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (D2, `AC8`, §2.2)
**Status:** ready
**Level:** standard
**Branch:** `feature/TASK-0223-race-gate-smoke`
**Created:** 2026-11-13
**Depends on:** TASK-0222

## Goal

Гейт видит контур: печатает `RC_RACE`, агрегирует набор `race` в
`quality-report.json`, и становится красным **только** при подтверждённом
баге smoke-подмножества (T1/T4/T5), не при флаке.

## Non-goals

- Полная таксономия в гейте не запускается (D2).
- Порог `error_rate_pct` у perf-профиля не меняется.

## Scope

- `.gitlab-ci.yml` — `RC_RACE=0` рядом с остальными, вызов
  `python tests/race/runner.py --profile smoke --report`, включение в
  `GATE` на quick-профиле по тому же правилу, что perf.
- `tests/quality_gate/aggregate.py` — константа `SUITES` с `race`,
  загрузка `tests/race/results/`, ключ `suites["race"]`.
- `tests/quality_gate/test_aggregate.py` — фикстура race-отчёта.

## Acceptance criteria

- [ ] **AC1** `tests/race/test_contour_contract.py::test_quality_gate_aggregates_the_race_suite`
      зелёный (сейчас красный — это его red-кадр).
- [ ] **AC2** `quality-report.json` содержит `suites.race` с `status`,
      `findings`, `subsuites`; markdown-отчёт показывает строку race.
- [ ] **AC3** Строка вердикта гейта: `RCs: e2e=… chaos=… security=… perf=… race=…`.
- [ ] **AC4** `flake` и `probabilistic bug` ниже порога не влияют на `GATE`.
- [ ] **AC5** Два develop-прогона подряд зелёные без ручных ретраев (журнал).

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_quality_gate_aggregates_the_race_suite` | contract | AC1 |
| T2 | `test_aggregate.py` — race-фикстура | unit | AC2 |
| T3 | развилка классификатора (bug/flake/порог) | unit | AC4 |
| T4 | два develop-прогона | CI-check | AC5 |

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: `test_quality_gate_aggregates_the_race_suite` — failed (2026-11-13)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»
