# TASK-0211 — commit-до-ответа: системное решение для остальных POST-хендлеров

**Spec:** — (продолжение TASK-0210, AC2)
**Design:** пока нет — задача в статусе backlog; `## Design` заполняется
на отдельном design review
**Status:** backlog
**Level:** standard
**Branch:** `feature/TASK-0211-commit-before-response-audit`
**Created:** 2026-11-13
**Source:** `tasks/TASK-0210-project-create-race.md` (Design п.3, AC2)

## Goal

Убрать класс гонки «ответ ушёл раньше commit» не по одному хендлеру, а
системно — так, чтобы новый POST-эндпоинт не мог снова породить FK 500
у клиента, который сразу дёргает зависимый запрос.

## Non-goals

- Не менять транзакционную модель БД (autocommit, retry, isolation level).
- Не переписывать read-эндпоинты.
- Не трогать поведение `GET …/features` на несуществующем проекте
  (отдельное решение из TASK-0210 Non-goals).

## Current state (находка TASK-0210, AC2)

`get_session` (`backend/app/shared/database.py:27-36`) коммитит в
yield-teardown, то есть **после** отправки ответа. Явный
`session.commit()` перед возвратом есть только в:

- `backend/app/api/v1/delivery.py` — features (`:88-99`), tasks;
- `backend/app/api/v1/structure.py` — components/modules (`:72`, `:171`);
- `backend/app/api/v1/projects.py` — `POST /projects` (TASK-0210, 2026-11-13).

Остальные ~29 POST-хендлеров (`projects` PATCH, `quality`, `task_workflow`,
`notifications`, `notification_channels`, `reporting`, `gitread`) живут на
teardown-commit и потенциально воспроизводят ту же гонку.

## Options to decide at design review

- **A. Per-handler commit** (текущий паттерн): явный `session.commit()`
  в каждом пишущем хендлере. Плюс — минимальный радиус, явно видно в
  диффе. Минус — забывается (эта задача существует именно из-за этого).
- **B. Commit в точке выхода запроса** (middleware или обёртка над
  `get_session`/`Depends`), гарантирующая commit до сериализации ответа.
  Плюс — по построению. Минус — одна ошибка ломает всё; нужен
  эквивалент «read-only сессий» и аккуратность с `StreamingResponse`,
  `FileResponse` и long-poll/SSE.
- **C. Гибрид**: системная гарантия + контрактный тест-страж, который
  падает на новом POST-хендлере без commit-до-ответа.

## Design questions

1. Какой вариант (A / B / C) и почему; как он уживается с SSE-стримами
   и `FileResponse`.
2. Можно ли проверить контракт статически (AST-тест «пишущий хендлер
   обязан коммитить до `return`») или только поведенческим тестом.
3. Поведение на исключении: rollback остаётся в teardown — подтвердить,
   что системный commit не маскирует ошибки.

## Acceptance Criteria

- [ ] **AC1** Design с решением (A/B/C) и матрицей рисков утверждён до
      production-кода.
- [ ] **AC2** Контракт «commit до ответа» закреплён тестом-стражем,
      который падает на новом POST-хендлере без соблюдения контракта.
- [ ] **AC3** Существующий бэкенд-сьют зелёный; perf smoke в
      `quality:gate` без `FK 500`-класса.
- [ ] **AC4** Список всех пишущих хендлеров и их состояние (commit /
      teardown / явно исключён) приложен к задаче.

## Design gate

- Level: standard
- Design: — (будет создан)
- Red evidence: n/a (тесты появятся с design)
- Open questions: 4 (см. `## Design questions`)
- Approved: — (ожидается)
