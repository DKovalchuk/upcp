# TASK-0293 — Уведомление с `user_id='system'` отравляет транзакцию запроса (claim → 2xx без записи)

**Spec:** — (находка пробы T6, TASK-0220)
**Design:** `## Design` ниже (standard)
**Status:** done (2026-12-02)
**Level:** standard
**Branch:** `feature/SPEC-0036-race-contour-finish`
**Created:** 2026-12-02
**Source:** T6 (`delivery-t6-task-claim`), прогон `20261202T141834Z-nightly`

## Находка (измерено на стенде `upcp-race`, 2026-12-02)

Проба T6 (8 разных агентов, одна `ready`-задача за барьером) дала
`O5: 8 winners among 8`: **все восемь claim ответили 2xx, и ни один не
сохранился** — `task_claim` = 0 строк, задача осталась `ready`,
`notification` = 0 строк.

Цепочка (лог app, `request_id=46b6ddfe…`):

1. `WorkflowService.claim` публикует `task.claimed`;
   `event_setup._handle_notification` вызывает `NotificationTrigger.trigger`;
2. `_resolve_target` для задачи без `assignee_id` возвращает `"system"`,
   а в `user_account` такого пользователя нет → `ForeignKeyViolation`
   (`fk_notification_user_id_user_account`, добавлен миграцией — в модели
   `Notification.user_id` FK не объявлен);
3. `trigger` ловит ошибку и делает только `session.expunge(...)`; **flush уже
   прервал транзакцию**, сессия остаётся в состоянии «нужен rollback»;
4. ответ клиенту уходит 2xx, затем `get_session` в teardown делает `commit`
   → `PendingRollbackError` → 500 в лог (клиент его уже не видит).

Итог: агент получает «claim принят», задача не забрана, уведомление не
создано. Тот же класс, что TASK-0210 («ответ раньше commit»), но причина —
проглоченная ошибка обработчика события, а не порядок коммита.

Почему юнит-тесты не видели: SQLite-схема тестов строится из моделей, а FK
живёт только в миграциях — расхождение модель↔БД (класс TASK-0291).

## Goal

Ошибка доставки уведомления не может отравить транзакцию запроса и не может
отдать клиенту несохранённый результат. Claim неназначенной задачи
сохраняется; несуществующий получатель — это «уведомление не доставляется»,
а не 2xx без записи.

## Non-goals

- Не менять схему БД и публичный контракт API.
- Не чинить TOCTOU самой claim-гонки (это отдельная находка, если проявится
  после фикса): здесь только отравление сессии.

## Design

1. **`NotificationTrigger.trigger`** (`backend/app/reporting/trigger.py`):
   - получатель проверяется на существование (`user_account`); неизвестный
     (`"system"`, agent-id в `assignee_id`, удалённый пользователь) → запись
     не создаётся, `WARNING` без PII, событие не прерывает запрос;
   - вставка идёт в `session.begin_nested()` (SAVEPOINT): любая ошибка
     доставки откатывает только уведомление, внешняя транзакция остаётся
     рабочей. `expunge`-хак удаляется — он не восстанавливает транзакцию.
2. **Контракт уведомлений остаётся**: у назначенной на пользователя задачи
   уведомление создаётся как раньше.
3. **Проверка:** unit-тесты на неизвестного получателя (строка не создана,
   `session.commit()` проходит), на существующего пользователя (строка
   создана); живой прогон T6 после пересборки стенда — claim сохраняется.

**Alternatives.** (a) Завести строку `system` в `user_account` — FK доволен,
но уведомление уходит в никуда и остаётся ловушка для agent-`assignee_id`;
(b) снять FK миграцией — теряем целостность. Отклонены.

**Risks.** Уведомления по неназначенным задачам больше не создаются —
потребителя у `user_id='system'` в коде нет (проверено grep).

## Acceptance criteria

- [x] **AC1** `trigger` с неизвестным получателем не создаёт `notification` и
      не ломает сессию (`session.commit()` после — успешен). Тесты
      `test_trigger_no_target_uses_system_user`,
      `test_an_agent_assignee_is_not_a_user_inbox`.
- [x] **AC2** `trigger` с существующим пользователем создаёт уведомление
      (`test_resolution_prefers_the_task_assignee`,
      `test_existing_*`); доставка best-effort
      (`test_a_delivery_failure_never_breaks_the_caller`).
- [x] **AC3** Живой claim `ready`-задачи без assignee на стенде с реальными
      миграциями: 201 и сохранённая запись — `task_claim` растёт, статус
      `claimed` (проверено после пересборки образа 2026-12-02).
- [x] **AC4** T6 после фикса: 500 на вставке ушли; осталась гонка claim →
      TASK-0294 (заведена и починена), затем T6 clean.

## Evidence (2026-12-02)

- Красные до фикса 4 теста → 12 passed: `backend/tests/test_notification_trigger.py`.
- Полный backend-набор: **1758 passed** (после записи baseline-исключения
  `reporting/trigger.py → app.identity.models` с reason + TASK-0293).
- Живой стенд: до фикса — `task_claim`=0, `notification`=0 при 8×2xx;
  после — claim сохраняется, `notification` не создаётся для `system`
  (в логе `notification skipped: event=… has no deliverable user`).
- Регресс-контроль: уведомления на реального пользователя работают.

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: unit-тесты на неизвестного получателя и на «сессия жива»
  пишутся первыми (красные на текущем `expunge`-коде)
- Open questions: 0
- Approved: Dmitry 2026-12-02 — «Чиним сейчас (TASK-0293)»
