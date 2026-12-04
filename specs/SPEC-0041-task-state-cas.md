# SPEC-0041 — Условная запись статуса задачи (compare-and-set)

**Status:** approved (2026-12-04)
**Level:** feature (меняет публичный контракт `PATCH`/`move`, трогает три пути записи)
**Created:** 2026-12-04
**Source:** находка контура гонок T3 — `bug (5/5)`, fingerprint `1cb1f6731903be6f` (TASK-0274, SPEC-0036 §таксономия)
**Design:** `design/DESIGN-0041-task-state-cas.md`

## 1. Problem

Задача в статусе `ready` допускает два взаимоисключающих перехода: агент
забирает её (`claim`), человек отменяет (`PATCH status=cancelled` или `/move`).
Все три пути **читают** `task.status`, проверяют его и пишут статус
**безусловно**:

- `TaskService.update` — `get` → `validate_transition(t.status, new)` → `setattr` → `flush`;
- `TaskService.move` — `get` → `find_path(t.status, target)` → `t.status = target` → `flush`;
- `WorkflowService.claim` — `get` → `status != "ready" → 409` → `add(claim)` + `status="claimed"` → `flush`.

Под `READ COMMITTED` два читателя видят `ready`, оба коммитят, и инвариант
«активный claim ⟺ статус `claimed`» ломается. Это измерено, а не выведено:
проба `delivery-t3-claim-vs-cancel` дала `bug (5/5)` — «the task is cancelled,
but 1 claim(s) stay active». Пользовательский эффект: агент держит заявку на
отменённой задаче, `release` ему уже нечем оправдать, а доска показывает
отмену.

## 2. Goal

Сделать переход статуса **условной записью**: пишет только тот, чьё ожидаемое
состояние ещё актуально; проигравший получает `409` и может перечитать задачу.
Инвариант «активный claim ⟺ `claimed`» держится при любой конкуренции.

## 3. Non-goals

- Не добавляем колонку версии и миграцию (`version_id_col`): CAS по статусу
  достаточен и не трогает схему.
- Не меняем `VALID_TRANSITIONS`/`HUMAN_TRANSITIONS`: отмена из `ready` —
  легитимное действие человека.
- Не трогаем `bulk_update` его статусный путь в этой спеке: он валидирует
  только первую задачу и заслуживает отдельного решения (риск зафиксирован,
  follow-up — §13).
- Не вводим идемпотентные ключи и ретраи на клиенте.

## 4. Methods

CAS на уровне строки: `UPDATE task SET status=:new, updated_at=now()
WHERE id=:id AND status=:expected`. `rowcount == 0` означает «состояние
изменилось» → `Conflict` (409). Для `claim` CAS выполняется **до** вставки
строки заявки: победитель CAS — единственный, кто вставляет claim; частичный
уникальный индекс `uq_task_claim_active` остаётся страховкой, а не арбитром.

## 5. Architecture and design

Контекст `delivery`, слой сервиса (отдельного repository-слоя в контексте нет;
вводить его ради одной операции — преждевременная абстракция).

| Файл | Изменение |
|---|---|
| `backend/app/delivery/service.py` | `_apply_status(task, new, expected)`; `update` и `move` идут через него |
| `backend/app/delivery/workflow.py` | `claim`: CAS `ready → claimed`, затем `add(claim)` |
| `backend/app/delivery/lifecycle.py` | без изменений (граф остаётся) |
| `backend/app/api/v1/delivery.py`, `task_workflow.py` | `409` в `responses`, текст ошибки |
| `backend/app/delivery/metrics_sampler.py` | счётчик конфликтов (наблюдаемость) |

События (`task.status_changed`, `task.claimed`) публикуются **после** успешного
CAS; проигравший не публикует ничего и не оставляет строку заявки.

## 6. Requirements (Given/When/Then)

- **R1** Given задача в `ready`, When агент клеймит, а человек отменяет
  одновременно, Then ровно один получает 2xx, второй — 409, и инвариант
  «активный claim ⟺ `claimed`» держится.
- **R2** Given задача уже `cancelled`, When приходит `PATCH status=claimed`,
  Then 409 (не 422): состояние изменилось под запросом.
- **R3** Given задача в `claimed`, When `/move` в `done` проходит по пути,
  Then CAS выполняется от `claimed` и фиксирует конечный статус один раз.
- **R4** Given два `PATCH` разных полей без статуса, When оба 2xx, Then оба
  изменения видны (T2 не регрессирует: CAS только для статуса).
- **R5** Given проигравший claim, When он смотрит на задачу, Then активной
  заявки нет и статус соответствует победителю.
- **R6** Given 409 от `/move`, When доска получает ответ, Then показывает
  «задача изменилась» и перечитывает список, а не молча оставляет карточку.

## 7. Acceptance criteria

- [ ] **AC1** `PATCH`/`move`/`claim` пишут статус только через CAS; при
      устаревшем ожидании — `409` с внятным `detail`.
- [ ] **AC2** Проба `delivery-t3-claim-vs-cancel` на стенде — `clean 0/5`.
- [ ] **AC3** Юнит-тест «две сессии, вторая пишет по устаревшему статусу» →
      `Conflict`; API-тесты на 409 для `PATCH`, `move`, `claim`.
- [ ] **AC4** События не публикуются проигравшим; строка claim не появляется
      при проигранном CAS.
- [ ] **AC5** Наблюдаемость: счётчик конфликтов и структурная лог-строка
      (`task_id`, `expected`, `path`) без секретов.
- [ ] **AC6** Фронтенд обрабатывает 409 от `/move`: уведомление + refetch.

## 8. Testing and verification

- Unit (SQLite): CAS-хелпер — успех, `rowcount == 0 → Conflict`, отсутствие
  записи при конфликте.
- Integration (две сессии на одном engine): второй писатель получает
  `Conflict`, первый сохраняется.
- API: `PATCH` 409, `move` 409, `claim` 409 (второй агент), 2xx-пути целы.
- Race: `delivery-t3-claim-vs-cancel` на `upcp-race` — `clean 0/5`; мутант
  «CAS заменён на безусловную запись» обязан дать `bug`.
- Регрессия: `python -m pytest backend/tests` (1760+), `tests/race`,
  `tests/quality_gate`; `quality:gate` в MR и develop.
- Frontend: unit-тест обработчика 409 в store/board + ручная проверка доски.

## 9. Practices

DDD: правка внутри `delivery`; API-контракт меняется осознанно (новый 409) и
документируется в OpenAPI (`docs/contracts/openapi.json` перегенерируется).
TDD: красные тесты до кода. Секретов нет.

## 10. Token economy and efficiency

Спека — контракт, не код: ≤ 10 строк сниппетов. Реализация — два небольших
файла сервиса + тесты; `AGENTS.md` не трогаем.

## 11. Risks and mitigations

| Риск | Митигация |
|---|---|
| 409 ломает клиентов, которые ждали 200 | фронтенд TASK-0276; 409 документирован; ретрай — перечитывание |
| Ложный 409 при двух законных последовательных действиях | CAS только когда `new != old`; `/move` в тот же статус возвращает задачу как раньше |
| SQLite-тесты не воспроизводят гонку | интеграционный тест двух сессий + живая проба на Postgres-стенде |
| `bulk_update` остаётся без CAS | зафиксировано в §3, follow-up в §13 |

## 12. Definition of Done

AC1–AC6, дизайн утверждён до кода, красные тесты зафиксированы, проба T3
зелёная, `PROJECT_STATUS`/таксономия/runbook обновлены, MR-пайплайн зелёный.

## 13. Task decomposition

| Task | Scope |
|---|---|
| TASK-0275 | backend CAS: `service.py`, `workflow.py`, 409 в API, метрика, тесты |
| TASK-0276 | frontend: обработка 409 от `/move`, уведомление + refetch, тест |
| (follow-up) | `bulk_update`: валидация каждого элемента и CAS или отказ от статусов в bulk |

## Design gate

- Level: feature
- Design: `design/DESIGN-0041-task-state-cas.md`
- Open questions: 0
- Approved: Dmitry 2026-12-04 — «Утверждаю SPEC-0041»
