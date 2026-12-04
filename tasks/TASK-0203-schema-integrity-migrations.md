# TASK-0203 — Целостность схемы: дубли FK и обратимость миграций

**Spec:** — (находки аудита)
**Design:** `design/DESIGN-0203-schema-integrity.md` (approved)
**Status:** DONE 2026-11-11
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

- [x] AC1–AC5 с evidence.
- [x] Design approved до миграции.
- [x] PROJECT_STATUS/CHANGELOG.

## Evidence

- **Red** — `check_schema_integrity.py` на dev до миграции: **28 проблем**
  (26 `duplicate_fk` + 2 `missing_fk`), rc=1.
- **AC1 (пустая БД)** — `upcp_migtest`: `alembic upgrade head` → 0024 →
  checker `schema integrity: OK (0 warning(s))`, rc=0.
- **AC2 (downgrade)** — там же: `downgrade 0021 → upgrade head` OK;
  `downgrade 0018 → upgrade head` OK; финальный checker OK. В логах
  прошли downgrade 0024→0019 и повторный upgrade.
- **AC3 (FK)** — dev после 0024: 28 канонических `fk_*`
  (26 нормализованных + notification + inbox), `agent_inbox_event.task_id`
  FK `convalidated = true`, `ix_agent_inbox_event_task_id` создан.
- **AC4 (CI)** — пайплайн MR **#627**, job `backend:migrations` success:
  `upgrade head` → checker OK; `downgrade 0024→0021`; `upgrade head`;
  `downgrade 0024→0018` (включая 0019); `upgrade head` → checker OK.
  CI Lint: `valid: true`, errors [].
- **Delivery** — MR **!139 merged** (`86f0432`); TASK-0203 DONE.
- **AC5 (данные)** — dev: notifications было 39 → стало 39, orphans 39,
  FK `fk_notification_user_id_user_account` `convalidated = false`
  (`NOT VALID`), миграция напечатала причину; stage (0 орфанов) не
  трогали — валидируется при следующем deploy:stage.
- **Дубли** — до 26 пар, после 0 (проверка checker и `pg_constraint`).
- **Версия** — dev `alembic_version = 0024`.

## Multi-factor analysis (2026-11-11)

| Аспект | Результат |
|--------|-----------|
| Требования | AC1–AC5 покрыты; D1–D8 соблюдены |
| Архитектура | одна новая ревизия + фиксы downgrade; история upgrade не переписана |
| Производительность | 26 таблиц: drop/add FK под коротким ACCESS EXCLUSIVE; на dev секунды |
| Безопасность | данные не удаляются; Notification FK NOT VALID не блокирует новые плохие строки |
| Надёжность/наблюдаемость | миграция логирует решение по орфанам; checker — единый CI-сигнал |
| Тесты | CI: upgrade + обе цепочки downgrade + integrity; локально пустая БД и dev |
| Документация | DESIGN-0203, TASK-0203/0206; PROJECT_STATUS/CHANGELOG — evidence-MR |
| Долг | 39 orphan-уведомлений и VALIDATE — TASK-0206 |
