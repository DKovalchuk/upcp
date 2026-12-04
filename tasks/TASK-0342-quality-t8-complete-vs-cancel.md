# TASK-0342 — область quality в контуре: проба T8 «complete против cancel»

**Spec:** SPEC-0036 (таксономия §1, оракулы §2)
**Design:** `## Design` ниже (standard)
**Status:** in_progress (approved 2026-12-04)
**Level:** standard
**Branch:** `feature/SPEC-0036-TASK-0342-quality-t8`
**Created:** 2026-12-04
**Source:** «осталось по покрытию» — область `quality` без единой пробы, класс T8 пуст

## Goal

Закрыть область `quality` и пустой класс T8 одной пробой: `POST
/tasks/{id}/complete` и `PATCH /tasks/{id}` (статус `cancelled`) одновременно —
принят должен быть ровно один переход, а строка читаться принятой.

## Current state

- В контуре 12 проб: области `delivery` и `identity`; `quality` — ноль.
- `TaskService.complete` (`backend/app/delivery/service.py:359`) пишет
  `task.status = "done"` напрямую: ни `validate_transition`, ни CAS из
  SPEC-0041 (`apply_status`), который стоит на `PATCH`/`move`.
- Класс T8 («порядок состояний») в таксономии есть, оракул O7 — нет.

## Design

**Инвариант (O7):** два перехода, нацеленных в **разные** статусы, не могут
оба получить 2xx; строка обязана читаться тем статусом, который был принят.
Оракул сравнивает намерение (сценарий кладёт `payload={"status": …}` в
write-наблюдение) с read-back — без таблиц и без догадок. Границы:

- меньше двух write-наблюдений, нет read-back, не-2xx read-back, непарсящийся
  payload, оба write в один и тот же статус → `env` (сломанная проба — не вердикт);
- оба 2xx → `bug`: «оба взаимоисключающих перехода приняты, строка читается X —
  признанный переход перезаписан»;
- ровно один 2xx, но строка читается другим статусом → `bug` (принятое не видно);
- ни одного 2xx → `clean` (сериализация сработала через отказ).

**Проба:** `quality-t8-complete-vs-cancel`, класс T8, оракул O7, профиль
nightly (smoke гейтит мержи — новую пробу туда не двигаем до критерия §6).
Сценарий: проект → фича → задача в `in_progress`; `asyncio.Barrier(2)`;
`complete` против `PATCH {"status":"cancelled"}`; read-back задачи.

**Ожидаемая находка:** `complete` без CAS — при READ COMMITTED оба пути могут
ответить 2xx и последний писатель затирает признанный переход. Если проба
даст `bug`, фикс — в `complete` через `apply_status` (как в SPEC-0041) и
регресс-тест, отдельной задачей.

## Acceptance Criteria

- [x] **AC1** O7 реализован и покрыт юнит-тестами (позитив, два 2xx, принятое
      не видно, оба отказа, три env-границы).
- [x] **AC2** Сценарий и гипотеза `quality-t8-complete-vs-cancel` связаны:
      контрактный тест падает, если класс/оракул/разметка пропадут.
- [x] **AC3** Живая калибровка на стенде: проба дала `bug (5/5)` — дефект есть
      и проба его видит (findings.json в `tests/race/results/20261204T155719Z-nightly/`).
- [x] **AC4** Таксономия и runbook обновлены: T8 → проба, O7 → реализован,
      число проб 13.

## Design gate

- Level: standard (новая проба в существующей таксономии; продукт не меняется)
- Approved: Dmitry 2026-12-04 — «Давай добивать остатки» (выбран блок
  «Покрытие: quality/structure + 2–3 класса»)

## Evidence

- `python -m pytest tests/race tests/quality_gate -q -o pythonpath=.` —
  **202 passed** (194 базовых + 7 O7 + 1 контрактный).
- **Живая калибровка (2026-12-04, стенд `upcp-race-ci`, порт 38085):**
  `quality-t8-complete-vs-cancel` — **bug (5/5)**:
  `O7: both exclusive targets were accepted (cancelled, done) and the row
  reads 'cancelled' — one acknowledged transition was overwritten`.
  Задача в `in_progress`; отмена идёт через `POST /tasks/{id}/move`
  (человеческий граф), завершение — `POST /tasks/{id}/complete`. Оба ответа
  2xx, строка остаётся в одном статусе: один клиент получил подтверждение
  перехода, которого в данных нет.
- Причина по коду: `TaskService.complete` (`backend/app/delivery/service.py:359`)
  пишет `task.status = "done"` напрямую — ни `validate_transition`, ни
  `apply_status` (CAS из SPEC-0041). `/move` CAS делает, `complete` — нет.
- Первая редакция пробы стартовала в `ready` и слала отмену в `PATCH`: там
  `in_progress/ready → cancelled` через PATCH запрещён графом, проба получала
  `422` и ложно «clean». Легальная пара — `in_progress` + `/move`; 5 мс
  форы отмене нужны, иначе более дешёвый `complete` всегда приходит первым и
  класс не провоцируется.
