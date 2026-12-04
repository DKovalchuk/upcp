# TASK-0223 — smoke-подмножество контура в `quality:gate`

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (D2, `AC8`, §2.2)
**Status:** done — AC1–AC5 закрыты (AC5: пайплайны 728 и 731)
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

- [x] **AC1** `tests/race/test_contour_contract.py::test_quality_gate_aggregates_the_race_suite`
      зелёный (сейчас красный — это его red-кадр).
- [x] **AC2** `quality-report.json` содержит `suites.race` с `status`,
      `findings`, `subsuites`; markdown-отчёт показывает строку race.
- [x] **AC3** Строка вердикта гейта: `RCs: e2e=… chaos=… security=… perf=… race=…`.
- [x] **AC4** `flake` и `probabilistic bug` ниже порога не влияют на `GATE`.
- [x] **AC5** Два develop-прогона подряд зелёные без ручных ретраев (журнал).
      Пайплайны 728 (`4e4a8e2`) и 731 (`10445bc`): в обоих три пробы
      `clean (0/5)`, `RCs: … race=0`, `quality gate exit: 0`, без ретраев.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_quality_gate_aggregates_the_race_suite` | contract | AC1 |
| T2 | `test_aggregate.py` — race-фикстура | unit | AC2 |
| T3 | развилка классификатора (bug/flake/порог) | unit | AC4 |
| T4 | два develop-прогона | CI-check | AC5 |
| T5 | `test_ci_gate_race_contract.py` (5 контрактов CI) | contract | AC3, AC4 |

## As-built (2026-11-17)

- `tests/quality_gate/markdown_report.py` — `SUITE_NAMES` + `race`;
  `_findings_lines` печатает подтверждённые находки гонок отдельным блоком.
- `tests/quality_gate/aggregate.py` — `SUITES = SUITE_NAMES` (один кортеж на
  два потребителя), `_load_race()` читает newest
  `race/results/*/findings.json`; находка = `bug` / `probabilistic bug`,
  `flake` и `env` считаются, но не гейтят; `suites.race` в отчёте.
- `.gitlab-ci.yml` — `RACE_*` в variables, `RC_RACE`, прогон
  `tests/race/runner.py --profile smoke --report` рядом с другими сьютами,
  `RC_RACE` в строке вердикта и в условии сбора app-логов, `tests/race/results/`
  в артефактах. Гейтит **только** `RC_RACE=1` (подтверждённая гонка);
  `RC_RACE=2` (env: стенд/логин) даёт WARN и в `GATE` не идёт.
- `parallel/lanes.yaml` — `parallel/lanes.yaml` переведён в `shared`
  (объявление слота/`extra_tasks` — часть взятия работы), файлы отчёта гейта
  добавлены в `paths` дорожки race (ими владеет и perf).
- **Дрейф, отдан владельцу:** `docs/ops/parallel-work.md` перечисляет
  `shared` без `parallel/lanes.yaml` — правка докой принадлежит дорожке
  platform (файл её), внесена в объём TASK-0304.
- **Порядок:** сделано до TASK-0222 (ночной `race:hunt`) — гейт-подмножество
  не от него зависит, а наоборот: ночному прогону нужен тот же исполняемый
  контур, который здесь подключён к CI.

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: `test_quality_gate_aggregates_the_race_suite` — failed (2026-11-13)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»
