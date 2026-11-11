# TASK-0203 — Целостность схемы: дубли FK и обратимость миграций

**Spec:** — (находки аудита)
**Design:** `design/DESIGN-0203-schema-integrity.md` (approved)
**Status:** in_progress
**Level:** feature
**Source:** pilot database-architect 2026-11-11 (TASK-0199)
**Created:** 2026-11-11

## Goal

Устранить дефекты целостности и обратимости, найденные аудитом миграций
0012–0023, не ломая существующие данные.

## Findings

1. **High** — `0019` создаёт вторые FK: `DROP CONSTRAINT IF EXISTS
   fk_<t>_<c>_<ref>` не совпадает с автоименем PG `<t>_<c>_fkey`; на
   `upcp-dev` подтверждено **26 дублей** (например
   `task_feature_id_fkey` + `fk_task_feature_id_feature`).
2. **High** — `downgrade 0019 → 0008` падает: `0019` снимает индексы,
   созданные в `0008`, а `0008.downgrade` вызывает `drop_index` без
   `if_exists`.
3. **High** — `downgrade 0023 → 0022` удаляет `file_*`, принадлежащие
   `0021`, и затем `0021.downgrade` падает на `drop file_size`; метаданные
   файлов теряются. `0021` фактически мертва — колонки дублированы в `0023`.
4. **Medium** — `0018.task_id` без FK и индекса; `0016.user_id` без FK на
   `user_account`.
5. **Low** — дубли FK дают двойные триггеры и повторную валидацию;
   `ix_audit_event_entity_type` избыточен (префикс другого индекса).

## Non-goals

- Не переписывать историю миграций; только новая миграция 0024 + тесты.
- Не менять модель данных продукта без отдельного решения.

## Design (заполнить при старте)

Варианты: (A) миграция 0024 удаляет автоименные дубли FK и добавляет
недостающие FK/индексы; (B) принять дубли и зафиксировать как долг —
отклонено, если (A) безопасна; (C) squash истории — отклонено (риск для
деплоев).

Обязательно: тест «upgrade head → downgrade до 0018 → upgrade head» на
пустой БД; проверка отсутствия дублей FK запросом к `pg_constraint`;
план отката для prod/stage.

## Acceptance Criteria

- **AC1.** На чистой БД после `upgrade head` нет дублей FK (запрос
  `pg_constraint` по `conname`).
- **AC2.** `downgrade 0019 → 0008` и `0023 → 0021` проходят без ошибок
  (или явно документированы как неподдерживаемые с защитой).
- **AC3.** `agent_inbox_event.task_id` и `notification.user_id` имеют FK с
  осмысленным ON DELETE; `user_id` приведён к `varchar(36)`.
- **AC4.** CI-тест обратимости на пустой БД зелёный (`0023→0021→head`,
  `0019→0018→head`, финальная проверка целостности).
- **AC5.** Данные не потеряны: dev — 39 уведомлений сохранены, FK
  `NOT VALID`; stage — 0 орфанов, FK валидирован.

## Open questions

- Политика для 39 orphan-уведомлений на dev (удалить/переназначить) —
  вынесена в **TASK-0206**, миграция безопасна при любом выборе.

## Design gate

- Level: feature
- Design: `design/DESIGN-0203-schema-integrity.md`
- Open questions: 1 — orphan-политика в TASK-0206, не блокирует
- Approved: Dmitry 2026-11-11 — "Поехали." (DESIGN-0203)

## Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0203 | 0024 + безопасные downgrade + checker + CI | — |
| TASK-0206 | очистка orphan-уведомлений и `VALIDATE CONSTRAINT` | TASK-0203 |

## DoD

- [ ] AC1–AC5 с evidence.
- [ ] Design approved до миграции.
- [ ] PROJECT_STATUS/CHANGELOG.
