# TASK-0183 — Data path для deploy-окружений вне build-директории раннера

**Spec:** mini-spec (AC ниже). Инцидент, зафиксированный в PROJECT_STATUS:
2026-11-06 stage/dev БД дважды уничтожены деплоями; 2026-11-07 `deploy:dev`
(пайплайн #558 после MR !112) снова оставил `upcp-dev` с пустой БД
(44 таблицы, 0 пользователей).

**Status:** DONE (2026-11-07)
**Branch:** `feature/TASK-0183-deploy-data-paths`
**Created:** 2026-11-07

## Цели задачи

1. Данные БД/Redis окружений `upcp-stage` и `upcp-dev` живут по постоянному
   абсолютному пути на хосте, не зависящему от checkout'а CI-раннера.
2. `deploy:dev`/`deploy:stage` больше не могут «переинициализировать» БД
   сменой build-директории; опечатка/регресс ловится контракт-тестом и
   pre-flight проверкой в самом job.
3. Локальный запуск compose (`./data/...`) не меняется.

## Факты (проверено 2026-11-07)

- `docker-compose.stage.yml` монтирует
  `${UPCP_DATA_POSTGRES:-./data/postgres-stage}`; в CI source резолвится
  **хостом**: `/builds/MLCZrzL_C/0/dmitry.kovalchuk/upcp/data/postgres-*`.
- `deploy:dev` задаёт `UPCP_DATA_POSTGRES: ./data/postgres-dev` +
  `GIT_STRATEGY: clone` → свежий checkout удаляет каталог → postgres
  `initdb` на пустом месте, alembic создаёт схему без данных.
- `deploy:stage` переменные данных вообще не задаёт → работает по
  compose-дефолту `./data/postgres-stage` (тот же `/builds`).
- Реальные данные stage сейчас лежат в рабочем дереве
  (`/home/dmitry/sources/upcp/data/postgres-stage`, 64.8 МБ, PG_VERSION 16,
  владелец uid 999) — т.е. ещё один «плавающий» путь.
- `upcp-dev` после деплоя: 44 таблицы, 0 пользователей.

## Решение

Канонический хост-путь: **`/var/lib/upcp/data`** (вне `/builds` и вне
репозитория). Deploy-джобы передают абсолютные пути:

```
UPCP_DATA_POSTGRES: /var/lib/upcp/data/postgres-stage   # (dev: ...-dev)
UPCP_DATA_REDIS:    /var/lib/upcp/data/redis-stage
```

Каталоги создаёт Docker на хосте при старте контейнера; официальные образы
postgres/redis в entrypoint выставляют владельца (`chown` при запуске от
root), поэтому ручная подготовка прав не нужна.
Перед `up -d` job проверяет, что ни один путь не начинается с `/builds`
(pre-flight guard, падает с понятным сообщением).

Миграция существующих данных — one-off, документирована в docs/11:
копирование каталога в новый путь с сохранением uid через контейнер.

## Acceptance Criteria

- [x] **AC1** `.gitlab-ci.yml`: `deploy:dev` и `deploy:stage` задают
  `UPCP_DATA_POSTGRES`/`UPCP_DATA_REDIS` **абсолютными** путями под
  `/var/lib/upcp/data`, не под `/builds`.
- [x] **AC2** Pre-flight guard в обоих deploy-job'ах: путь под `/builds`
  (или относительный) → job падает до `up -d`.
- [x] **AC3** `docker-compose.stage.yml` сохраняет относительные дефолты
  (`./data/...`) — локальный запуск не ломается.
- [x] **AC4** Контракт-тест `backend/tests/test_deploy_data_paths.py`:
  абсолютность/расположение путей, наличие guard'а, дефолты compose,
  упоминание пути в docs.
- [x] **AC5** Данные stage перенесены на `/var/lib/upcp/data/postgres-stage`;
  stage поднят с новыми путями, данные целы (пользователи/задачи), login
  отвечает как здоровый (401, не 500).
- [x] **AC6** Docs: `docs/11-docker-and-ports.md` §Data paths (+ runbook
  миграции), task-файл, PROJECT_STATUS.

## Evidence

- **Red → green**: `pytest backend/tests/test_deploy_data_paths.py` →
  **3 failed** (абсолютные пути, guard, docs) → после правок **4 passed**;
  CI YAML валиден (`yaml.safe_load`), `deploy:stage` переменные читаются.
- **Миграция**: `docker run … alpine cp -a` скопировал
  `data/postgres-stage` (64.8 МБ, uid 999) и `data/redis-stage` в
  `/var/lib/upcp/data/` (источник оставлен как rollback-копия).
- **Stage live**: стек поднят на новых путях, `upcp-stage-db-1` монтирует
  `/var/lib/upcp/data/postgres-stage`; в БД **2 пользователя / 139 задач /
  alembic 0023**; app healthy, nginx 200, login `401` (не `500`);
  prometheus stage: `pg_up=1` c меткой `environment=stage`.
- Прочее: при первом `up -d` Grafana попыталась взять dev-порт 33000
  (root `.env` приоритетнее дефолтов) — перезапуск с полным набором
  stage-портов (`UPCP_PORT_*`) прошёл чисто; контракт не затронут.
