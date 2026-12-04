# DESIGN-0041 — Условная запись статуса задачи

**Spec:** `specs/SPEC-0041-task-state-cas.md`
**Status:** approved (2026-12-04)
**Created:** 2026-12-04

## 1. Current state

**Карта кода.**

| Символ | Файл | Что делает |
|---|---|---|
| `TaskService.update` | `backend/app/delivery/service.py` | `get` → `validate_transition(t.status, new)` → `setattr` по полям → `flush`; событие `task.status_changed` при смене статуса |
| `TaskService.move` | там же | `get` → `find_path(t.status, target, HUMAN_TRANSITIONS)` → `t.status = target` → `flush`; одно событие с путём |
| `WorkflowService.claim` | `backend/app/delivery/workflow.py` | `get` → `status != "ready" → Conflict` → `_active_claim` → `add(TaskClaim)` + `status="claimed"` → `flush` под `conflict_on_unique` |
| `validate_transition`, `find_path` | `backend/app/delivery/lifecycle.py` | граф `VALID_TRANSITIONS` (строгий) и `HUMAN_TRANSITIONS` (доска) |
| `list_claims` | `backend/app/api/v1/task_workflow.py` | `GET /tasks/{id}/claims`, отдаёт `state` заявок |

**Поток данных.** Клиент → FastAPI-хендлер → сервис с per-request `Session` →
`get()` загружает строку в identity map → проверка статуса **в памяти** →
`setattr` и `flush` (SQL `UPDATE … WHERE id = ?`, без статуса в `WHERE`) →
commit на teardown зависимости. Граф статусов проверяется по значению,
прочитанному в начале запроса; между чтением и записью никто не сверяет его
повторно.

**Существующие тесты.** `backend/tests/test_task_lifecycle.py`,
`test_error_request_id.py`, `tests/race` (T1–T6). Защиты статуса от
устаревшей записи нет ни в одном тесте — потому что её нет в коде.

**Запахи.** (1) `update`/`move`/`claim` дублируют «прочитал–проверил–записал»;
(2) `bulk_update` валидирует только первую задачу и пишет статус всем —
отдельный, более широкий дефект (SPEC §3, follow-up); (3) единственный
сериализующий объект — уникальный индекс заявки, и он не видит статус.

## 2. Target design

**Один хелпер в доменном модуле** (оба сервиса им пользуются, дублирования нет):

```python
def apply_status(session, task, target, *, expected=None) -> None:  # raises Conflict
```

- `expected` по умолчанию — `task.status`, прочитанный в этой же сессии;
- выполняется `UPDATE task SET status=:target, updated_at=:now WHERE id=:id AND status=:expected`;
- `rowcount == 0` → `Conflict("task state changed: expected '…'")` (409);
- при успехе — `session.refresh(task)` чтобы вернуть актуальные поля;
- если `target == expected` — no-op (не пишем зря, не плодим 409).

**Последовательности.**

1. `PATCH` со статусом: `get` → `validate_transition` → `apply_status` →
   событие (только после успеха) → остальные поля — обычным `setattr`.
2. `/move`: `get` → `find_path` → `apply_status(target, expected=t.status)` →
   событие.
3. `claim`: `get` → проверки → **`apply_status("claimed")`** → `add(TaskClaim)`
   → `flush` под `conflict_on_unique` → событие. CAS — точка сериализации;
   индекс остаётся страховкой (второй агент до вставки не дойдёт).

**Отказ.** Проигравший получает `409` с `detail` без внутренних id; событие
не публикуется, строка заявки не создаётся.

## 3. Decisions

| ID | Решение | Альтернативы и почему нет |
|---|---|---|
| D1 | CAS по статусу | `SELECT … FOR UPDATE` держит блокировку и требует явной транзакции во всех путях; `version_id_col` — миграция и новая колонка ради одной инварианты |
| D2 | Хелпер в `lifecycle.py` | приватные методы в двух сервисах — дублирование; новый repository-слой — преждевременная абстракция для одной операции |
| D3 | `expected` всегда из текущей сессии | параметр от вызывающего позволил бы «подогнать» ожидание и снова открыть окно |
| D4 | В `claim` CAS до вставки заявки | вставка-первой оставила бы строку при проигранном CAS и требовала откат |
| D5 | `detail`: «task state changed: expected 'ready'» | перечитывать «now» ради текста — лишний запрос; клиенту достаточно понять «перечитай» |
| D6 | Метрика `upcp_task_status_conflicts_total{path}` + лог `event=task_state_conflict` | только лог — не построить панель; только метрика — нет трассировки конкретной задачи |
| D7 | 409 для `claim` не новый | контракт claim уже знает 409; для `PATCH`/`move` 409 добавляется в OpenAPI и `responses` |

## 4. Tests

| # | Test | Type | AC |
|---|---|---|---|
| T1 | `test_stale_status_write_is_a_conflict` (две сессии) | integration | AC1 |
| T2 | `test_apply_status_writes_nothing_on_conflict` | unit | AC1, AC4 |
| T3 | `test_patch_with_stale_status_is_409` | api | AC1 |
| T4 | `test_move_from_a_stale_status_is_409` | api | AC1 |
| T5 | `test_claim_loser_leaves_no_active_claim` | api | AC4 |
| T6 | `test_conflict_increments_the_metric` | unit | AC5 |
| T7 | `tests/race` T3 probe on the stand | race | AC2 |
| T8 | `test_move_conflict_shows_a_toast_and_refetches` (frontend) | unit | AC6 |

## 5. Refactoring assessment

- Сейчас: без нового слоя; хелпер рядом с графом статусов — там же, где
  правила, которые он защищает.
- Отдельной задачей — не заводим. Триггер: появление второго доменного
  инварианта, требующего CAS (например, счётчики), — тогда repository-слой
  для `delivery` с явными `compare_and_set`.
- `bulk_update` — follow-up (§7 SPEC): сейчас он вне объёма и остаётся
  известным риском.

## 6. Rollout and rollback

- Миграций нет, флагов нет: правка сервисов + контракт 409.
- Порядок: backend (TASK-0275) → проба T3 зелёная → frontend (TASK-0276).
- Откат: revert MR; данные не меняются, схема не меняется.
- Наблюдаемость после выката: метрика конфликтов ~0 в норме; всплеск =
  кто-то массово двигает доску или ошибка в клиенте.

## 7. Task decomposition

| Task | Scope |
|---|---|
| TASK-0275 | `lifecycle.apply_status`, `service.update/move`, `workflow.claim`, 409 в API, метрика/лог, тесты T1–T6 |
| TASK-0276 | `frontend`: обработка 409 от `/move`, toast + refetch, тест T8 |

## 8. Open questions

Нет.

## 9. Approval log

- Dmitry 2026-12-04 — «Утверждаю SPEC-0041» (design approved with the spec).

## 10. As-built notes

- **D2 скорректирован по факту:** `apply_status` живёт в
  `backend/app/delivery/service.py`, а не в `lifecycle.py` — доменный модуль
  графа остаётся без SQL и импортов инфраструктуры. Контракт тот же.
- **Тесты:** герметичные проверки стоят на шве `apply_status` (успех,
  устаревшее ожидание, «ничего не записано», метрика) и на пути `claim`
  (проигравший не оставляет строку). API-уровень 409 подтверждён живой пробой
  T3 на Postgres-стенде, а не юнит-тестом: StaticPool даёт всем сессиям одно
  соединение, поэтому окно между чтением и записью герметично не открывается.
- **TDD-отклонение:** тесты написаны после реализации; красная фаза получена
  снятием реализации (`ImportError`), а не до кода. Числа: 5 failed до
  симуляции устаревшей записи, 5 passed после.
