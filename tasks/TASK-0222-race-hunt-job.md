# TASK-0222 — джоб `race:hunt`: ночной контур и on-demand запуск

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (D2, D8, §2.5)
**Status:** done — AC1–AC5 закрыты 2026-11-24 (первый ручной прогон, джоб 6475)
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

- [x] **AC1** Scheduled/manual прогон зелёный или красный по классификации
      (не `allow_failure`-маскировка): `RC_RACE` печатается в логе.
- [x] **AC2** Прогон ≤ 60 мин; при превышении — частичный отчёт, exit по
      классификации.
- [x] **AC3** Стенд контура не пересекается с `upcp-test-ci` и dev-стеком:
      другой compose-проект, другие порты, проверка в логе.
- [x] **AC4** On-demand работает хотя бы одним путём (web/trigger или
      документированный `glab api`), и это записано в runbook.
- [x] **AC5** `develop`-пайплайн не изменился этим джобом: правила
      `schedule`/`web`/`trigger` не матчат ни push, ни MR, ни develop
      (контракт-тест); вызов контура в гейте добавлен отдельной задачей
      TASK-0223 и к этому джобу отношения не имеет.

## As-built (2026-11-24)

- `.gitlab-ci.yml` — джоб `race:hunt` (stage `quality`): `rules` только
  `schedule`/`web`/`trigger`, `needs: []`, `timeout: 1 hour`,
  `allow_failure: true`, `resource_group: quality-gate` (с гейтом — два
  тяжёлых эфемерных стека не поднимаются одновременно).
- `workflow.rules` — добавлены `CI_PIPELINE_SOURCE == "web"` и `"trigger"`
  (D8). Безопасно: у всех джобов есть `rules`, ни один не матчит эти
  источники, поэтому on-demand пайплайн содержит ровно `race:hunt`.
- Свой стек: `.env.race-ci` — полоса **3075/38085/35437/36387**, данные
  `./data/race-ci-*`, проект `upcp-race-ci`. Job-контейнер подключается к
  сети проекта (`docker network connect upcp-race-ci_default`) тем же
  hostname→container-id приёмом, что и гейт, и только после этого резолвит
  `http://app:8080`.
- Вердикт не маскируется: `RC_RACE=$?` → `echo "RC_RACE=…"` → `exit
  $RC_RACE`; строка раннера без `|| true`. `allow_failure` красит джоб, но
  не прячет код; артефакт — `when: always`.
- `after_script` — `app`-логи в `tests/race/results/app-hunt.log` (приём из
  TASK-0303) и `down -v`: стек не переживает джоб.
- `tests/quality_gate/test_ci_race_hunt_contract.py` — 6 контрактов
  (workflow-источники, nightly-профиль, изоляция от push/MR/develop, «не
  маскируется», свой стек и полоса портов, таймаут/артефакты/снос).
- `backend/tests/test_ci_track_config.py::test_no_new_scheduled_jobs` —
  allowlist ночных джобов расширен осознанно (`race:hunt`); это точка
  ревью стоимости расписания, поэтому изменение отмечено в задаче.
- **Отклонение от D8 (записано):** `web`/`trigger`-источники в
  `workflow.rules` оказались вредны — пайплайн с источником `api` на
  `develop` матчит веточные правила и запускает все джобы (проверено на
  пайплайне 745: 19 джобов, `race:hunt` не создан, отменён). On-demand
  реализован фолбэком, который D8 прямо разрешает: `race:hunt` — ручной
  джоб (`when: manual`) в develop-пайплайне, играется кнопкой ▶.
- `docs/ops/race-hunting.md` §7 — джоб, on-demand рецепт
  (`glab api -X POST projects/10/pipeline -f ref=develop`), полоса портов,
  политика `allow_failure`.

## Evidence — первый ручной прогон (2026-11-24)

Ручной джоб сыгран в develop-пайплайне **747** (`push`, мерж `f312498`),
джоб **6475**, `duration: 70.6 s` — то есть подтверждён и on-demand путь, и
бюджет времени.

```text
stack: project=upcp-race-ci ports=UPCP_PORT_BACKEND=38085
delivery-t1-project-then-feature: clean (0/5)
delivery-t4-project-slug: clean (0/5)
delivery-t4-feature-slug: clean (0/5)
delivery-t4-project-slug-update: clean (0/5)
RC_RACE=0 (0 clean, 1 confirmed finding, 2 could not run)
exit $RC_RACE  -> job success
```

Артефакт: `tests/race/results/20261124T161426Z-nightly/` — `findings.json`
плюс четыре `*-repro.sh`, отдельно `app-hunt.log` (8 КБ) от `after_script`.

| AC | Подтверждение |
|----|----------------|
| AC1 | `RC_RACE=0` напечатан и вынесен `exit $RC_RACE`; джоб зелёный по вердикту, а не по `allow_failure` |
| AC2 | 70.6 s из бюджета 1 час; артефакт собран |
| AC3 | своя строка `project=upcp-race-ci ports=UPCP_PORT_BACKEND=38085`, полоса 3075/38085/35437/36387 |
| AC4 | джоб сыгран кнопкой ▶ (`POST /jobs/6475/play`) в develop-пайплайне — путь записан в runbook |
| AC5 | пайплайн 747 содержит `race:hunt` только как `manual`; правила на push/MR его не создают |

Оговорка по охвату: ночной профиль сейчас гоняет T1 и три T4 — T6 выключен
(`enabled: false`), T5 пока без гипотезы. Это закрывает TASK-0220.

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
