# TASK-0206 — Orphan-уведомления на dev и VALIDATE FK

**Design:** `design/DESIGN-0203-schema-integrity.md` (D4, §6.5)
**Status:** backlog
**Level:** micro
**Depends on:** TASK-0203
**Source:** TASK-0203 (39 уведомлений без `user_account` на dev)
**Created:** 2026-11-11

## Goal

Убрать расхождение данных, из-за которого FK `notification.user_id`
остаётся `NOT VALID` на dev после миграции 0024.

## Факты

- dev: **39** уведомлений с `user_id`, отсутствующим в `user_account`;
  stage: **0**.
- После 0024 FK создан `NOT VALID` на dev и валидирован на stage.
- Новые уведомления уже ограничены FK; проблема только в старых строках.

## Micro-design

- What: выбрать политику для 39 строк и применить, затем
  `ALTER TABLE notification VALIDATE CONSTRAINT
  fk_notification_user_id_user_account`.
- Where: dev-БД (`upcp-dev-db-1`), SQL + отчёт в задаче.
- Verify: `select count(*)` орфанов = 0; `convalidated = true`;
  `check_schema_integrity.py` не сообщает `not_valid`.

Варианты: (A) удалить orphan-уведомления — они недоставимы ни одному
пользователю; (B) переназначить на `admin@upcp.dev`; (C) оставить
`NOT VALID` и закрыть долгом. Выбрать при старте, зафиксировать причину.

## Acceptance Criteria

- **AC1.** Политика зафиксирована с rationale.
- **AC2.** Орфанов 0; FK `convalidated = true`.
- **AC3.** `scripts/check_schema_integrity.py` на dev — exit 0.
- **AC4.** Данные других таблиц не затронуты (counts до/после).

## Verification

- SQL-отчёт до/после; вывод checker.
- `git grep` по документации политики (docs/ops).

## Design gate

- Level: micro
- Design: `## Micro-design` выше
- Approved: — (при старте)

## DoD

- [ ] AC1–AC4 с evidence.
- [ ] PROJECT_STATUS обновлён.
