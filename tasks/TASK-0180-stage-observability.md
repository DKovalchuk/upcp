# TASK-0180 — Контур наблюдаемости для stage

**Spec:** mini-spec (AC ниже) — производный от SPEC-0024 (observability stack
для test-стека). Запрос владельца 2026-11-06: «Запусти контур наблюдаемости
для стейджа».

**Status:** DONE (AC 8/8 verified 2026-11-06)
**Branch:** `feature/TASK-0180-stage-observability` → **MR !109**
**Created:** 2026-11-06

## Цели задачи

1. Сервисы контура (prometheus/grafana/loki/tempo/otel-collector) доступны для
   stage-стека под профилем `observability`, не влияя на деплой-джобы (профиль
   в CI не активируется).
2. Stage-app скрейпится prometheus'ом (`/metrics`) и готов к OTLP-трейсам
   (экспортер + endpoint).
3. Порты контура stage изолированы от dev/test — канонический префикс
   `UPCP_PORT_*` (контракт TASK-0119).

## Факты окружения (проверено 2026-11-06)

- Stage = compose-проект `upcp-stage` (`docker-compose.stage.yml`), app
  `UPCP_ENV=stage`. `app/shared/tracing.py`: для `env ∉ (local, test)` —
  `OTLPSpanExporter()` (gRPC, default endpoint `localhost:4317`, переопределяется
  `OTEL_EXPORTER_OTLP_ENDPOINT`).
- **В stage-образе OTLP-экспортера нет** (`ModuleNotFoundError: opentelemetry.exporter`)
  → tracing падает в console-fallback. Пакет добавляется в
  `backend/requirements.txt`; активация трейсов — после следующего билда образа
  (следующий `deploy:stage`) — зафиксировано как AC-девиация ниже.
- Порты: dev 39090/33000, test 39091/33001/3101/3201/4319/4320 (+pushgateway
  39092) → stage: **39093/33002/3102/3202/4321/4322** (свободность проверена).
- Ловушка env-precedence (memory `compose-live-run-pitfalls`): shell
  наследует root `.env` (`UPCP_PORT_*`, `GRAFANA_ADMIN_PASSWORD`) — при
  ручном запуске снимать `env -u …`, иначе dev-порты перебьют stage-дефолты.
- `deploy:stage`/`deploy:dev` в `.gitlab-ci.yml` не активируют профиль
  `observability` — контур запускается вручную на хосте.

## Acceptance Criteria

- [x] **AC1** `docker-compose.stage.yml`: сервисы `prometheus`, `grafana`,
  `loki`, `tempo`, `otel-collector` — все под `profiles: [observability]`,
  порты-дефолты stage (39093/33002/3102/3202/4321/4322), монтирование
  `./observability/*`, named volumes `*-stage-data`, бинды на 127.0.0.1.
- [x] **AC2** сервис `app` получает
  `OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4317` (gRPC).
  (В контейнере подтверждено inspect'ом.)
- [x] **AC3** `observability/prometheus-stage.yml`: jobs `upcp-app`
  (`app:8080/metrics`, label `environment: stage`), `upcp-otel`
  (`otel-collector:8889`), self-scrape; `rule_files: alerts.yml`; без
  pushgateway. (Live: targets up ×3, `up{job="upcp-app"} = 1`.)
- [x] **AC4** `backend/requirements.txt`: `opentelemetry-exporter-otlp-proto-grpc`
  (пин по конвенции файла). Девиация: в текущем образе пакета нет —
  активация OTLP-экспорта после следующего билда (см. «Отклонения»).
- [x] **AC5** `.env.stage.example`: секция портов контура (stage-значения).
- [x] **AC6** Контур запущен на stage (`--profile observability`) и
  верифицирован live: prometheus targets up (upcp-app = UP), grafana
  `/api/health` + provisioned datasources, loki/tempo `/ready` 200, scrape
  app-метрик присутствует.
- [x] **AC7** Docs sync: `docs/11-docker-and-ports.md` (stage-колонка +
  строки loki/tempo/otel + stage-запуск), `docs/ops/observability-stack.md`
  (§8.1 stage + таблица портов dev/test/stage). `docs/ops/environments.md` —
  не потребовался (таблица описывает только core-порты, они не менялись).
- [x] **AC8** Deploy-джобы не затронуты: `.gitlab-ci.yml` без изменений;
  core-сервисы пересоздавались только для применения stage-портов с
  сохранением секрета и образа (live: nginx 3070 / app 38081 / db 35433 /
  redis 36382). Scratch-проверка: profiled-контейнеры переживают
  deploy-style `up -d --force-recreate --remove-orphans`.

## Test design (red → green)

Расширение `backend/tests/test_observability_configs.py` (текстовые
контракты в стиле файла):

| # | Тест | Тип |
|---|------|-----|
| T1 | `test_stage_compose_observability_services_present` — 5 сервисов, каждый с `profiles`/`observability`, `UPCP_PORT_*` со стейдж-дефолтами, `127.0.0.1` бинды | позитив |
| T2 | `test_stage_app_sets_otlp_endpoint` — `OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4317` в app-блоке | позитив |
| T3 | `test_prometheus_stage_scrapes_app_with_stage_label` — jobs, `environment: stage`, `app:8080`, отсутствие `upcp-security` | позитив + негатив |
| T4 | `test_stage_ports_do_not_collide_with_dev_test` — 39093/33002/3102/3202 ≠ dev/test дефолтов | граница |
| T5 | `test_requirements_include_otlp_exporter` — пин в `backend/requirements.txt` | позитив |

Red-факт: на момент написания ни T1–T5 не существуют, compose-файл контура не
содержит — прогон до реализации падает (проверяется).

## Отклонения / out of scope

- **Трейсы активируются не сразу**: пакет в образ попадёт при следующем билде
  (следующий `deploy:stage`); до этого — console-fallback (текущее
  поведение). AC4 закрывает подготовку, живой экспорт трейсов проверяется
  после билда.
- **Логи → Loki**: collector logs-пайплайн есть, но app не эмитит OTLP-логи
  (stdout only) — как и в test-стеке; вне объёма.
- **Pushgateway не нужен**: security-прогоны на stage не выполняются.
- **Дашборды**: stage использует provisioning test-стека (общий mount) —
  папка «UPCP Test Environment» видна и в stage; косметика → follow-up.
- **CI data-path fix** (инцидент 2026-11-06, stage wipe) — отдельная задача
  в очереди PROJECT_STATUS, не здесь.

## Evidence

- **Red → green** (2026-11-06): до реализации
  `backend/tests/test_observability_configs.py` → `4 failed, 7 passed`
  (T1/T2/T3/T5 красные; T4-граница уже зелёная — core-порты stage не
  пересекались и раньше) → после реализации **`11 passed`**.
- **Полный CI-скоуп локально**: `pytest backend/tests -q -n auto` →
  **1578 passed**, coverage **91.44%**; `ruff check backend` +
  `ruff format --check backend` → clean; `mypy backend/app` →
  **119 files, no issues**.
- **Live на stage** (2026-11-06): порты 3070/38081/35433/36382 +
  39093/33002/3102/3202/4321/4322; prometheus targets
  `prometheus|upcp-app|upcp-otel` = **up**, `up{job="upcp-app"}=1`;
  grafana `/api/health` ok (admin_stage, datasources Prometheus/Loki/Tempo
  provisioned); loki/tempo `/ready` = 200; collector «Everything is ready»;
  app healthy, alembic 0023, 2 users / 139 tasks; login probe **401**
  напрямую и через nginx; `"level": "ERROR"` в логах app = 0
  (span'ы ERROR на `POST /auth/login` — reject-telemetry моих probe-401,
  TASK-0169, не серверные ошибки).
- **Env-precedence ловушка поймана вживую**: shell-наследие root `.env`
  (`UPCP_PORT_*`, `GRAFANA_ADMIN_PASSWORD`) перебило и `-u`, и дефолты —
  первый запуск поднял контур на dev-портах (39090/33000), а `up -d app`
  пересоздал db на 35432. Лечение: создан untracked `.env.stage` (из
  example + текущий секрет) + `--env-file .env.stage` + `env -u …` на
  каждый ручной запуск; данные БД не пострадали (0023/2/139 после
  пересозданий). Задокументировано в docs/11 и docs/ops/observability-stack.
- **Survivability**: scratch-стек под profile-контейнером пережил
  deploy-style `docker compose up -d --force-recreate --remove-orphans`
  (контур не считается сиротой) — деплой-джобы контур не убьют.
- **Коммиты**: `40bf825` (docs(status): инцидент stage-wipe),
  `37ae033` (test: контракт-тесты red), `f7c2529` (feat: контур + OTLP
  endpoint), + docs/status коммит этой ветки.
- **MR**: **!109** (основной: контур + контракт-тесты + docs) + **!110**
  (follow-up: aspect-review фиксы). Develop **#552 quality:gate success —
  `RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0`, exit 0**, все джобы
  включая build + deploy:dev.
- `.gitlab-ci.yml` не изменён (AC8) — контур запускается только вручную.
