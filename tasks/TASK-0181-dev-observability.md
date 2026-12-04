# TASK-0181 — Контур наблюдаемости для dev

**Spec:** mini-spec (AC ниже) — производный от SPEC-0024 (port configuration)
и TASK-0180 (stage-контур, образец). Запрос владельца 2026-11-07:
«Сделай контур наблюдаемости для dev окружения по образцу stage».

**Status:** DONE (2026-11-07)
**Branch:** `feature/TASK-0181-dev-observability`
**Created:** 2026-11-07

## Цели задачи

1. Dev-стек (`docker-compose.yml`, проект `upcp`) получает тот же контур, что
   stage: prometheus + grafana + loki + tempo + otel-collector под профилем
   `observability`, не влияя на обычный `up -d`.
2. Dev-app скрейпится prometheus'ом и шлёт OTLP-трейсы в коллектор —
   включая env `local`, где раньше жёстко выбирался console-экспортер.
3. Порты контура dev изолированы от test/stage по контракту `UPCP_PORT_*`
   (SPEC-0024 / TASK-0119) и зафиксированы в docs/11 и `.env.example`.

## Факты окружения (проверено 2026-11-07)

- Dev = корневой `docker-compose.yml` (проект `upcp`, `.env.example` как
  шаблон): app 38080, db 35432, redis 36380, nginx 3072; `UPCP_ENV=local`.
  CI-стек `upcp-dev` — это `docker-compose.stage.yml` под своим именем
  проекта, профиль `observability` деплой-джобы не включают.
- `app/shared/tracing.py`: для `env ∈ (local, test)` — **всегда**
  console-экспортер; OTLP включается только явным endpoint'ом или env ≠
  local/test. Для dev нужен OTLP по факту заданного
  `OTEL_EXPORTER_OTLP_ENDPOINT` (опт-ин), иначе трейсы некуда слать.
- Занятые порты хоста на момент задачи: 3102/3202/4321/4322 (stage-контур),
  39093/33002, 9090 (чужой процесс), 3072/3073, 38080/38083, 35432/35435,
  36380/36384. Свободны: 3100/3101, 3200/3201, 4317–4320, 39090/33000.
- Общий `observability/otel-collector-config.yaml` жёстко помечает метрики
  `environment: test` (const_labels + attributes) — при переиспользовании в
  dev/stage метки врут. Коллектор поддерживает подстановку
  `${env:VAR:-default}` → делаем метку env-driven, дефолт `test`
  (обратная совместимость теста).
- В образе dev-app нет `opentelemetry-exporter-otlp-proto-grpc` (как было в
  stage до TASK-0180); пакет уже в `backend/requirements.txt`, активируется
  на следующем билде образа — здесь код и провайдер готовы.

## Распределение портов (SPEC-0024)

| Сервис | Dev | Test | Stage |
|--------|-----|------|-------|
| Prometheus | 39090 | 39091 | 39093 |
| Grafana | 33000 | 33001 | 33002 |
| Loki | **3100** | 3101 | 3102 |
| Tempo | **3200** | 3201 | 3202 |
| OTel gRPC / HTTP | **4317 / 4318** | 4319 / 4320 | 4321 / 4322 |

Обоснование dev-значений: нативные порты образов (dev — основное локальное
окружение), сейчас свободны, не пересекаются с test/stage; переопределяются
через `.env.dev`/shell.

## Acceptance Criteria

- [x] **AC1** `docker-compose.yml`: `prometheus`, `grafana`, `loki`, `tempo`,
  `otel-collector` — под `profiles: [observability]`, бинды `127.0.0.1`,
  дефолты 39090/33000/3100/3200/4317/4318, dedicated named volumes
  `*-dev-data`; prometheus монтирует `prometheus-dev.yml` + `alerts.yml`.
- [x] **AC2** Grafana dev: provisioning datasources/dashboards (общий mount,
  как в stage) + `GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH`.
- [x] **AC3** `observability/prometheus-dev.yml`: jobs `upcp-app`
  (`app:8080/metrics`, `environment: dev`), `upcp-otel`
  (`otel-collector:8889`), self-scrape; `rule_files: alerts.yml`; без
  pushgateway.
- [x] **AC4** app dev получает `OTEL_EXPORTER_OTLP_ENDPOINT:
  http://otel-collector:4317`.
- [x] **AC5** `app/shared/tracing.py`: OTLP-экспортер выбирается, если
  задан `OTEL_EXPORTER_OTLP_ENDPOINT`, даже при `env=local`; схема `http://`
  → `insecure`; при отсутствии пакета — прежний console-fallback.
- [x] **AC6** `otel-collector-config.yaml`: метка окружения env-driven
  (`${env:OTEL_DEPLOYMENT_ENVIRONMENT:-test}`); dev-коллектор получает
  `OTEL_DEPLOYMENT_ENVIRONMENT: dev`, stage — `stage` (исправление метки).
- [x] **AC7** `.env.example`: `UPCP_PORT_LOKI/TEMPO/OTEL_GRPC/OTEL_HTTP`
  с dev-значениями.
- [x] **AC8** Контракт-тесты в `backend/tests/` (red → green): состав
  сервисов/порты/volumes, prometheus-dev, OTLP-endpoint в app, отсутствие
  коллизий dev↔test↔stage, env-label коллектора, выбор экспортера.
- [x] **AC9** Docs sync: `docs/11-docker-and-ports.md` (dev-колонка + запуск
  контура dev), `docs/ops/observability-stack.md` (§8 dev + таблица портов),
  CHANGELOG [Unreleased], PROJECT_STATUS.
- [x] **AC10** Live-проверка на хосте: контур поднят на dev-портах,
  prometheus targets up, grafana `/api/health` + datasources, loki/tempo
  `/ready`, OTLP-трейс доходит до Tempo.

## Test design (red → green)

`backend/tests/test_observability_configs.py` (текстовые контракты в стиле
файла):

| # | Тест | Тип |
|---|------|-----|
| T1 | `test_dev_compose_observability_services_present` — 5 сервисов, profile, dev-порты, `127.0.0.1`, `*-dev-data` volumes | позитив |
| T2 | `test_dev_app_sets_otlp_endpoint` | позитив |
| T3 | `test_prometheus_dev_scrapes_app_with_dev_label` — jobs, label, alerts, без `upcp-security` | позитив + негатив |
| T4 | `test_dev_ports_do_not_collide_with_test_stage` | граница |
| T5 | `test_collector_environment_label_is_env_driven` — `${env:...:-test}` + dev/stage задают переменную | позитив |

`backend/tests/test_tracing.py`:

| # | Тест | Тип |
|---|------|-----|
| T6 | `local` без endpoint → console | позитив |
| T7 | `local` + endpoint → OTLP (опт-ин) | позитив |
| T8 | `stage` без endpoint → OTLP (прежнее поведение) | регрессия |
| T9 | `test` без endpoint → console | регрессия |

Red-факт: T1–T5 падают (сервисов/конфига нет), T6–T9 — `ImportError`
(хелпера выбора экспортера нет).

## Отклонения / out of scope

- **Трейсы активируются после пересборки образа**: пакета
  `opentelemetry-exporter-otlp-proto-grpc` в текущем dev-образе нет →
  `console`-fallback до `docker compose build app`. Живая проверка пайплайна
  выполняется синтетическим OTLP-запросом в коллектор.
- **Tempo metrics_generator** по-прежнему пишет `environment: test` и шлёт
  remote-write в prometheus без `--web.enable-remote-write-receiver`
  (общий конфиг, как в test/stage) — отдельный follow-up, не в объёме.
- **Дашборды**: dev-grafana использует provisioning test-стека (общий mount,
  как stage) — папка «UPCP Test Environment» видна и в dev; косметика →
  follow-up.
- **Pushgateway** dev не нужен (security-прогоны на dev не идут).
- `.gitlab-ci.yml` не меняется: профиль `observability` в CI не включается.
- **stage-коллектор** получит метку `OTEL_DEPLOYMENT_ENVIRONMENT=stage` при
  следующем пересоздании: локально нет `.env.stage`, а compose интерполирует
  весь файл (нужен `UPCP_SECRET_KEY`), поэтому контейнер stage не трогали.

## Evidence

- **Red → green** (2026-11-07): до реализации
  `test_observability_configs.py` + `test_tracing.py` → **14 failed,
  13 passed** (5 контрактов dev + 8 тестов выбора экспортера красные) →
  после реализации **26 passed** (оставшееся падение
  `test_tracer_creates_span` — предсуществующая изоляция теста: падает и на
  исходной версии файла при запуске в одиночку, в полном прогоне зелёный).
- **Полный CI-скоуп**: `.venv/bin/python -m pytest backend/tests -q -n auto`
  → **1591 passed**, coverage **91.41%**; `ruff check backend` +
  `ruff format --check backend` clean; `mypy backend/app` → **119 files,
  no issues**.
  (Запуск `.venv/bin/pytest backend/tests` без `python -m` не видит
  `bootstrap_upcp` — предсуществующая особенность `pythonpath=["backend"]`.)
- **Конфиги**: `docker compose --profile observability config` — dev и stage
  OK; `otel-collector-contrib validate` с `OTEL_DEPLOYMENT_ENVIRONMENT=dev` —
  exit 0. Поймано вживую: `prometheus-dev.yml` создан с правами 0600 →
  prometheus restart-loop `permission denied` → `chmod 664` (контейнер читает
  от non-root).
- **Live dev** (2026-11-07): контур поднят
  (`upcp-prometheus-1`/`grafana`/`loki`/`tempo`/`otel-collector` на
  39090/33000/3100/3200/4317-4318); `/-/ready` 200, `/api/health` 200,
  loki/tempo `/ready` 200; prometheus targets `upcp-app` **up**,
  `up{job="upcp-app"}` = 1 с `environment="dev"`; grafana datasources
  Prometheus/Loki/Tempo provisioned; синтетический OTLP (`POST :4318/v1/traces`
  + `/v1/metrics`) → метрика `upcp_dev_probe_metric` в prometheus с
  `environment="dev"`, `deployment_environment="dev"`, трейс
  `a1b2c3d4…f90` найден в tempo `/api/search`.
- **End-to-end app**: `docker compose build app` (образ без OTLP-пакета) →
  `up -d app` → лог `Tracing initialized with OTLP exporter
  (endpoint=http://otel-collector:4317)`, `env=local`, health 200; после
  запросов tempo `/api/search?tags=service.name=upcp-backend` → **5 трейсов**
  (`GET /health`, `GET /metrics`); `"level": "ERROR"` в логах app = 0.
