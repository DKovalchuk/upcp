# TASK-0222 — джоб `race:hunt`: ночной контур и on-demand запуск

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (D2, D8, §2.5)
**Status:** ready
**Level:** standard
**Branch:** `feature/TASK-0222-race-hunt-job`
**Created:** 2026-11-13
**Depends on:** TASK-0219, TASK-0220, TASK-0221

## Goal

Полная таксономия гоняется по расписанию и по требованию, на
изолированном стенде, ≤ 60 минут, с артефактами и понятным exit-кодом;
`quality:gate` не меняется.

## Non-goals

- Джоб не блокирует мерж и не трогает `develop`-стадию.
- Не меняет `quality:gate` (это TASK-0223).

## Scope

- `.gitlab-ci.yml` — job `race:hunt` в стадии `quality`:
  `rules: schedule → nightly; web/trigger → nightly`, `allow_failure: true`,
  artifacts `tests/race/results/**`, таймаут 60 мин.
- `workflow.rules` — добавить `$CI_PIPELINE_SOURCE == "web"` и
  `== "trigger"`, иначе on-demand пайплайн не поднимется (D8: если правило
  добавить нельзя без побочных эффектов — on-demand через ручной
  `glab api`-триггер, это записать в runbook).
- Изолированный стенд: свой `COMPOSE_PROJECT_NAME`, свой префикс портов,
  префикс данных `race-<run-id>-`; host-allowlist в `runner.py`.
- `race:hunt` вызывает `python tests/race/runner.py --profile nightly --report`.

## Acceptance criteria

- [ ] **AC1** Scheduled/manual прогон зелёный или красный по классификации
      (не `allow_failure`-маскировка): `RC_RACE` печатается в логе.
- [ ] **AC2** Прогон ≤ 60 мин; при превышении — частичный отчёт, exit по
      классификации.
- [ ] **AC3** Стенд контура не пересекается с `upcp-test-ci` и dev-стеком:
      другой compose-проект, другие порты, проверка в логе.
- [ ] **AC4** On-demand работает хотя бы одним путём (web/trigger или
      документированный `glab api`), и это записано в runbook.
- [ ] **AC5** `develop`-пайплайн не изменился: `quality:gate` не вызывает
      контур до TASK-0223.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | CI Lint + job-контракт (grep rules) | CI-check | AC1, AC5 |
| T2 | прогон по расписанию/вручную | integration | AC2, AC3 |
| T3 | on-demand запуск | manual | AC4 |

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: n/a — CI-правка; проверка = CI Lint + пробный прогон (V1–V3)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»
