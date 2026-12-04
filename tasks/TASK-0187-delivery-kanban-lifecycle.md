# TASK-0187 — Delivery: канбан по умолчанию, жизненный цикл, карточка и панель задачи

**Spec:** mini-spec (AC ниже). Запрос владельца 2026-11-08, пп.2–5.

**Status:** DONE 2026-11-08
**Branch:** `feature/TASK-0186-dashboard-delivery-observability`
**Created:** 2026-11-08

## Проблемы (воспроизведены на dev 2026-11-08)

1. Во вкладке Delivery по умолчанию открывается список; канбан — опция.
2. Задачи в `in_progress` показываются в колонке Backlog.
3. Перенос Backlog → In Progress даёт `422`:
   - фронт шлёт `status: "in-progress"` — схема требует `^[a-z_]+$`
     (дефис запрещён), значит допустимо только `in_progress`;
   - даже с `in_progress` жизненный цикл запрещает прямой переход
     `backlog → in_progress` (нужен `backlog → ready → claimed → in_progress`).
4. Карточка задачи перегружена и неудобна; панель деталей задачи требует
   переработки.

## Решение

### Канонические статусы (единый источник во фронте)

`frontend/src/lib/task-status.ts`: статусы, подписи, цвета и маппинг
колонок. Колонки — макро-состояния, целевые статусы:

| Колонка | Статусы | Цель drop |
|---------|---------|-----------|
| Backlog | `backlog`, `ready` | `backlog` |
| In Progress | `claimed`, `in_progress`, `blocked`, `needs_clarification`, `changes_requested` | `in_progress` |
| Review | `ready_for_review` | `ready_for_review` |
| Done | `done`, `cancelled` | `done` |

### Машина состояний: реальные возвраты

Добавляем в `VALID_TRANSITIONS` возвраты, которые нужны людям:

- `in_progress → backlog`, `in_progress → cancelled`
- `blocked → backlog`, `blocked → cancelled`
- `needs_clarification → backlog`, `needs_clarification → cancelled`
- `ready_for_review → backlog`, `ready_for_review → cancelled`
- `changes_requested → backlog`, `changes_requested → cancelled`
- `done → backlog` (переоткрыть)
- `cancelled → backlog` (восстановить)

После этого любая колонка достижима из любого статуса.

### Перемещение как путь по графу

`PATCH /tasks/{id}` остаётся строгим (агентские контракты и тесты 422).
Новый `POST /api/v1/tasks/{id}/move {status}`:

1. BFS по `VALID_TRANSITIONS` находит кратчайший путь;
2. статус выставляется атомарно один раз (промежуточные состояния не
   фиксируются);
3. публикуется одно событие `task.status_changed` (old → final, `path`);
4. недостижимый целевой статус → `422` с понятным detail.

### UI

- Delivery по умолчанию — канбан; список переключается кнопкой.
- Карточка: заголовок (2 строки), фича-чип, приоритет с подписью,
  статус-бейдж, исполнитель; hover-действия «Открыть»/смена статуса.
- Панель задачи: широкий Sheet, липкая шапка (заголовок, статус,
  приоритет, действия), метаданные, вкладки с иконками, единые пустые
  состояния; смена статуса через `/move` с подсказкой о недоступности.

## Acceptance Criteria

- [x] **AC1** Delivery открывается канбаном; список — переключатель.
- [x] **AC2** Задачи `in_progress` и производные статусы — в In Progress.
- [x] **AC3** Backlog → In Progress проходит на dev (200), карточка
      переезжает; события/аудит — один переход.
- [x] **AC4** Возврат в Backlog и «на доработку» работают из In Progress,
      Blocked, Needs clarification, Review, Changes requested, Done.
- [x] **AC5** Недопустимый статус/цель → 422 с понятным detail.
- [x] **AC6** Карточка и панель задачи переработаны; клавиатура и ARIA
      сохранены; сборка и тесты зелёные.
- [x] **AC7** Документация: lifecycle, API, task-файл, PROJECT_STATUS.

## Test design (red → green)

Backend (`backend/tests/test_task_move_api.py`, `test_lifecycle.py`):

| # | Тест | Тип |
|---|------|-----|
| B1 | BFS: `backlog → in_progress` = `[ready, claimed, in_progress]` | позитив |
| B2 | BFS: `done → backlog` (переоткрытие) | позитив |
| B3 | BFS: неизвестный статус → `None` | негатив |
| B4 | `POST /move` backlog→in_progress: 200, final status, одно событие | позитив |
| B5 | `POST /move` done→backlog: 200 | граница |
| B6 | `POST /move` target `in-progress` → 422 (схема) | негатив |
| B7 | `PATCH /tasks/{id}` done→backlog остаётся 422 (регрессия) | регрессия |

Frontend (`BoardView.test.tsx`, `DeliveryPage.test.tsx`,
`TaskDetailSheet.test.tsx`):

| # | Тест | Тип |
|---|------|-----|
| F1 | `in_progress`/`blocked` рендерятся в In Progress | позитив |
| F2 | drop вызывает `moveTask` с `in_progress` | позитив |
| F3 | Delivery по умолчанию — board | позитив |
| F4 | селект статуса в панели шлёт канонический статус | позитив |
| F5 | карточка показывает фичу, приоритет, статус, исполнителя | позитив |

## Evidence

- Backend: `1650 passed` (coverage gate); targeted lifecycle/move suite 86
  passed; `ruff check`/`ruff format --check`/`mypy` clean (122 files).
- Frontend: `493 passed` (59 files), `npm run lint` 0 errors, `npm run build`
  OK.
- Live `:3073`:
  - `POST /api/v1/tasks/<id>/move {"status":"in_progress"}` из `backlog` →
    **200**, `status=in_progress`; возврат в `backlog` → **200**;
  - `{"status":"in-progress"}` → **422**
    (`String should match pattern '^[a-z_]+$'`);
  - Delivery открывается канбаном (`Task board`, 4 колонки), карточка
    `in_progress` — в колонке In Progress; переключатель List view работает;
  - после MR !119 доска загружает все задачи проекта (пагинация по 100,
    hard cap 1000), а не первую страницу из 20.
- E2E: `delivery.spec.ts` + `agent-workflow.spec.ts` — 28/30 локально, два
  изолированных таймаута проходят поодиночке; quality gate 571 — success.
- MRs: !116 (основная реализация), !117/!118 (list-view helpers),
  !119 (полная загрузка задач).
