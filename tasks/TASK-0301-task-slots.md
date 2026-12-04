# TASK-0301 — слоты номеров задач под спеку

**Spec:** — (продолжение TASK-0300; продуктовая идея — `docs/drafts/work-management-capability.md`)
**Design:** `## Design` ниже (standard)
**Status:** done (2026-12-04) — `lane:check` зелёный в MR и в develop
**Level:** standard
**Branch:** `feature/TASK-0301-task-slots`
**Created:** 2026-11-16
**Source:** предложение владельца «резервировать слот номеров под фичу» + анализ 2026-11-16

## Goal

Номер задачи выдаётся из слота её спеки, а не «где-то в диапазоне дорожки»:
номер → спека читается сразу, коллизии невозможны, внеспековая работа живёт
в tail-блоке.

## Non-goals

- **Не трогаем порты стендов, Grafana UID, префиксы метрик и артефактов** —
  это ломающие места, решение по ним отдельное (прямое указание владельца,
  2026-11-16).
- Не перенумеровываем существующие задачи.
- Не вводим слоты для дорожки perf — её задачи ведёт параллельный трек.

## Design

**Данные (2026-11-16):** 209 задач; по спекам 10/9/7/7/6/6/5/5/4, плюс 28 с
`mini-spec` и 6 без спеки. Максимум 10 → **размер слота 10**; внеспековой
трети нужен **tail**-блок.

**Модель.** `Lane.slots: [{range, spec|tail}]`; слот обязан лежать внутри
`reserved` дорожки, слоты не пересекаются, `exclude` не попадает в слот.
`find_slot` → слот по номеру; `allocate_slot` → первый свободный блок 10;
`next_free_number` → минимальный свободный номер в слоте (с учётом уже
занятых файлов `tasks/TASK-*`).

**Проверка.** `lane.py check` читает `**Spec:**` из файла задачи и падает,
если спека не совпадает со слотом; tail принимает любую спеку молча
(это его назначение). Хронологию берём из `Created:` — дыры в слоте нормальны.

**Risks.** Слот может устареть при переименовании спеки → номер остаётся
номером, ссылка правится в реестре отдельным MR; цена ошибки — один
предупреждающий `check`.

## Acceptance criteria

- [x] **AC1** Валидация: слот вне диапазона, пересечение слотов, слот на
      `exclude` — `LaneError` (тесты).
- [x] **AC2** `allocate_slot` берёт первый свободный блок, учитывая
      `extra_tasks` и слоты (в т.ч. слот внутри блока) — тесты.
- [x] **AC3** `next_free_number` и CLI `seat` выдают следующий номер
      (сейчас `seat race SPEC-0036` → TASK-0270).
- [x] **AC4** `check` падает на несовпадении `Spec:` и слота, молчит на tail.
- [x] **AC5** Реестр: race 270–279 SPEC-0036 + 290–299 tail,
      platform 300–309 tail; документация в `docs/ops/parallel-work.md` §3a.
- [x] **AC6** `lane:check` зелёный в MR: пайплайны 764/768/774 —
      `lane:check success` (и develop 775).

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_slots_must_live_inside_the_lane_range` | unit | AC1 |
| T2 | `test_slots_must_not_overlap_each_other` | unit | AC1 |
| T3 | `test_allocate_slot_skips_spent_numbers_and_existing_slots` | unit | AC2 |
| T4 | `test_allocate_slot_skips_a_slot_inside_the_block` | unit | AC2 |
| T5 | `test_allocate_slot_fails_when_the_lane_is_full` | unit | AC2 |
| T6 | `test_next_free_number_inside_a_slot` | unit | AC3 |
| T7 | `test_task_spec_must_match_its_slot` | unit | AC4 |
| T8 | `test_tail_slot_accepts_any_spec_silently` | unit | AC4 |

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: `backend/tests/test_parallel_lanes.py` — collection error до
  появления `allocate_slot`/`find_slot`/`next_free_number` (2026-11-16)
- Open questions: 0
- Approved: Dmitry 2026-11-16 — «то, что не ломает давай делать»

## Closure (2026-12-04)

Слито в develop (`cfc4a78`). AC6 закрыт фактом: `lane:check` — `success` в
MR-пайплайнах 764, 768, 774 и в develop-пайплайнe **775** (`9d728db`).
Слоты работают: побочный эффект — появление SPEC-0040 в слоте 280–289 без
правки кода (`docs/ops/parallel-work.md` §3a).
