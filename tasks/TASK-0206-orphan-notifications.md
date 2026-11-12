# TASK-0206 — Orphan-уведомления на dev и VALIDATE FK

**Design:** `design/DESIGN-0203-schema-integrity.md` (D4, §6.5)
**Status:** DONE 2026-11-12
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

**Решение D1 (2026-11-12): вариант A — удалить.** Evidence: все 39 строк
недоставимы по определению — `default` (21), `system` (17), удалённый
аккаунт `cfc0a481…` (1); всего в `notification` ровно 39 строк, т.е.
валидных уведомлений нет. Переназначение (B) не помогает UI (фронтенд
читает bucket `default`, не id админа) и засоряет инбокс; (C) оставляет
вечный warning в checker. Удаление в транзакции, SQL фиксируется ниже.

**Следствие (вне scope, уже покрыто TASK-0164 O4):** после VALIDATE
вставки `user_id='system'/'default'` начнут отбиваться FK — ровно как на
stage, где FK уже валиден; `trigger.py` их молча expunge'ит. Контракт
bucket'а (auth subject вместо spoofable `user_id`) — TASK-0164, не эта
задача.

## Acceptance Criteria

- **AC1.** Политика зафиксирована с rationale.
- **AC2.** Орфанов 0; FK `convalidated = true`.
- **AC3.** `scripts/check_schema_integrity.py` на dev — exit 0.
- **AC4.** Данные других таблиц не затронуты (counts до/после).

## Verification

- SQL-отчёт до/после; вывод checker.
- `git grep` по документации политики (docs/ops).

## Evidence (2026-11-12)

**AC1 — политика.** D1 = удалить (rationale в Micro-design). Backup 39
строк до удаления: `/tmp/upcp-orphan-notifications-2026-11-12.tsv`
(хостовый артефакт, в git не кладётся; содержит `id,user_id,type,title,
entity_type,entity_id,created_at`).

**AC2 — данные + FK.** Выполнено на `upcp-dev-db-1` одной транзакцией:

```sql
BEGIN;
DELETE FROM notification WHERE id IN (
  SELECT n.id FROM notification n
  LEFT JOIN user_account u ON u.id = n.user_id
  WHERE u.id IS NULL
);
ALTER TABLE notification VALIDATE CONSTRAINT fk_notification_user_id_user_account;
COMMIT;
```

Вывод: `DELETE 39` → `ALTER TABLE` → `COMMIT`. После:
`orphans=0`, `fk_validated=true`.

**AC3 — checker.** Было: warning `notification FK not valid`. Стало:

```text
$ DATABASE_URL=postgresql+psycopg://upcp:***@127.0.0.1:35435/upcp \
    .venv/bin/python scripts/check_schema_integrity.py
schema integrity: OK (0 warning(s))
exit=0
```

**AC4 — counts до/после (dev).**

| table | до | после |
|---|---|---|
| notification | 39 | 0 |
| notification_channel | 3 | 3 |
| task | 54 | 54 |
| user_account | 1 | 1 |
| project | 3 | 3 |
| feature | 11 | 11 |
| evidence | 7 | 7 |
| review_round | 6 | 6 |
| review_finding | 4 | 4 |
| audit_event | 25 | 25 |
| agent_inbox_event | 0 | 0 |

**Stage:** орфанов 0 и FK уже валидирован миграцией 0024 — действий не
требуется.

**Замечание (вне scope).** После VALIDATE вставки `user_id='system'` /
`'default'` на dev отбиваются FK — ровно как на stage; `trigger.py`
молча expunge'ит такие уведомления. Контракт bucket'а — TASK-0164 (O4).

## Design gate

- Level: micro
- Design: `## Micro-design` выше (D1 = удалить, 2026-11-12)
- Approved: Dmitry 2026-11-12 — "Я согласен с твоим предложением по
  плану дальнейшей работы. Поехали!" (TASK-0206 — первый пункт плана)

## DoD

- [x] AC1–AC4 с evidence (выше).
- [x] PROJECT_STATUS обновлён.
