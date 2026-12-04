# TASK-0184 — Пересид dev после фикса data-path + актуализация seed-тулинга

**Spec:** mini-spec (AC ниже). Запрос владельца 2026-11-07: «Сначала починить
data-path, потом пересидить dev» (TASK-0183 выполнен, деплой перевёл
`upcp-dev` на `/var/lib/upcp/data/postgres-dev`, БД осталась пустой).

**Status:** DONE (2026-11-07)
**Branch:** `feature/TASK-0184-dev-reseed`
**Created:** 2026-11-07

## Цели

1. Восстановить наполнение dev (structure → quality → workflow-механики →
   SQL backfill) на постоянном пути данных, чтобы следующий деплой его не стёр.
2. Привести seed-скрипты в соответствие с текущим API (SPEC-0028:
   обязательные scopes у agent-ключей, MCP аутентифицируется ключом).

## Что устарело в seed-тулинге (найдено при прогоне)

- `seed_mechanisms.py` создавал agent-токены без `scopes` → fail-closed
  (SPEC-0028) → claim-негативы получали **403** вместо 409/404;
- проверка «invalid transition ready_for_review → backlog» использовала
  `t_gate` — после review-секции его статус уже не тот, ожидание 422
  превращалось в ложный 200;
- `seed_backfill.sql` жёстко искал `admin@dev.com` (первый аккаунт теперь
  любой) → membership не создавался;
- `verify_seed.py` ходил в `/mcp` с web-JWT → **401** (MCP требует
  `X-Agent-Token`);
- `seed_dev.py` создавал только 2 проекта, а verify ждёт ≥3 (портфолио).

## Изменения

- `scripts/seed_mechanisms.py`: токены со `scopes: [agent:self,
  agent:workflow, agent:mcp]`; отдельная probe-задача для forbidden-edge.
- `scripts/seed_dev.py`: третий проект «DePIN AI Network» (портфолио ≥3).
- `scripts/seed_backfill.sql`: psql-переменная `seed_email` (`-v`), дефолт
  `admin@dev.com` сохранён.
- `scripts/verify_seed.py`: MCP-проверка минтит ключ `agent:mcp` и идёт с
  `X-Agent-Token`.

## Acceptance Criteria

- [x] **AC1** dev-БД на `/var/lib/upcp/data/postgres-dev` (после деплоя
  TASK-0183), чистый цикл: wipe → initdb → alembic 0023 → `/auth/setup`.
- [x] **AC2** `seed_dev` / `seed_full` / `seed_mechanisms` — exit 0,
  negative paths **11/11**.
- [x] **AC3** `seed_backfill.sql` с `-v seed_email` — exit 0 (membership 1,
  analytics 35, stale_claims 1).
- [x] **AC4** `verify_seed.py` — **56/56 PASS**, exit 0.
- [x] **AC5** UI-путь: nginx `:3073` 200, login через nginx 200.
- [x] **AC6** Документация: task-файл, PROJECT_STATUS, CHANGELOG; пароль
  первого аккаунта — только в untracked `.env.dev.local`.

## Evidence

- Данные dev: **3 проекта / 11 фич / 54 задачи / 25 audit-событий**,
  пользователь `admin@upcp.dev` (пароль в `.env.dev.local`, gitignored).
- `verify_seed.py`: 56/56 (включая MCP `tools/list` 200 с agent-ключом,
  dashboard stats, attention-секции, SSE, evidence/review-раунды).
- Mount: `upcp-dev-db-1` → `/var/lib/upcp/data/postgres-dev` (вне `/builds`).
- Замечание (в очередь): у `upcp-dev` в env остался
  `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317`, но контейнера
  коллектора в проекте `upcp-dev` нет → OTLP-экспортеры ретраят в логах;
  для dev-деплоя нужен способ отключить OTLP (`OTEL_TRACES_EXPORTER=none`).
