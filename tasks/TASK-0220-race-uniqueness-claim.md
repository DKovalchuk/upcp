# TASK-0220 — контур гонок: оракулы O4/O5, T4 (slug) и T6 (claim)

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (§2.2, D4)
**Status:** ready
**Level:** standard
**Branch:** `feature/TASK-0220-race-uniqueness-claim`
**Created:** 2026-11-13
**Depends on:** TASK-0219

## Goal

Проверить оракулы уникальности и claim на живом стенде: ровно один успех
при N одновременных претендентах, остальные — 409 (не 500), и получить
минимум одну находку или доказанное «чисто» с repro.

## Non-goals

- Не чинить найденные гонки в этой задаче: находка → отдельный TASK.
- Не расширять таксономию за пределы T4/T6.

## Scope

- `tests/race/oracles.py` — **O4** (ровно один 201 при уникальном ключе,
  остальные 409) и **O5** (ровно один успешный claim).
- `tests/race/hypotheses/delivery.yaml` — гипотезы `T4` (`POST /features`,
  `POST /projects` с одинаковым slug) и `T6` (`POST /tasks/{id}/claim`).
- `tests/race/scenarios/test_delivery_t4.py`, `test_delivery_t6.py` —
  `asyncio.Barrier`, N=8, фиксированный seed.

## Acceptance criteria

- [ ] **AC1** Unit-тесты оракулов на подставных наблюдениях: O4/O5 зелёные
      при одном успехе, красные при двух, `env` при 5xx стенда.
- [ ] **AC2** Прогон T6 на стенде: либо находка (2×2xx / 500 вместо 409)
      с `repro.sh`, либо «чисто» с указанием N и повторов.
- [ ] **AC3** Прогон T4: то же для slug-гонки.
- [ ] **AC4** Каждая находка имеет fingerprint и не дублируется повторным
      прогоном (`reproducibility`, `repro_path`).

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_oracles.py::test_o5_two_successes_violate` | unit | AC1 |
| T2 | `test_oracles.py::test_env_verdict_on_5xx` | unit | AC1 |
| T3 | `test_delivery_t6.py` (стенд) | integration | AC2 |
| T4 | `test_delivery_t4.py` (стенд) | integration | AC3 |
| T5 | повторный прогон → тот же fingerprint | integration | AC4 |

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: unit-тесты оракулов пишутся первыми (красные до реализации)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»
