# TASK-0220 — контур гонок: оракулы O4/O5, T4 (slug) и T6 (claim)

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (§2.2, D4)
**Status:** done — T6 зелёная на здоровой сборке; две находки вынесены (TASK-0293, TASK-0294)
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

- [x] **AC1** Unit-тесты оракулов на подставных наблюдениях: O4/O5 зелёные
      при одном успехе, красные при двух, `env` при 5xx стенда. O5
      ужесточён до `losers=(409,)` (D3): 403 в гонке — красный.
      `tests/race/test_oracles.py`, `test_claim_probe.py` — 34 passed.
- [x] **AC2** Прогон T6 на стенде: **две находки**, обе вынесены
      (TASK-0293 — отравление транзакции уведомлением, TASK-0294 — 500
      вместо 409), после их фикса — «чисто»: один победитель из 8, 5/5.
- [x] **AC3** Прогон T4: три гипотезы slug (create/feature/update) — clean
      0/5 на том же стенде.
- [x] **AC4** Каждая находка имеет fingerprint (`abe986cd95d3912a` для T6) и
      `repro.sh`; повторный прогон даёт тот же fingerprint.

## Evidence (2026-12-02, стенд `upcp-race` :38084)

| Прогон | Что | Итог |
|---|---|---|
| `20261202T141834Z-nightly` | T1, T4×3, T6 на сборке до фиксов | T1/T4 clean; T6 `O5: 8 winners among 8` + `task_claim`=0 строк, `notification`=0 |
| после TASK-0293 | T6 | `4/5`: 4×500 вместо 409 (`UniqueViolation`, `uq_task_claim_active`) |
| после TASK-0294 | T6, nightly, smoke | T6 clean 0/5 («exactly one winner among 8»); nightly 5/5 clean, smoke 4/4 clean |

Побочный результат: `--notify` отработал вживую — `event=race_notify
reason=finding status=sent` (Telegram).

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: unit-тесты оракулов пишутся первыми (красные до реализации)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»
