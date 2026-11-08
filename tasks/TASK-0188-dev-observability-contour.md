# TASK-0188 — Контур наблюдаемости для dev-деплоя (`upcp-dev`, :3073)

**Spec:** mini-spec (AC ниже), производный от TASK-0180/0181/0182.
Запрос владельца 2026-11-08, п.6: «Проверь метрики что попадают в контур
наблюдаемости» → решение владельца: «Подключить dev к контуру».

**Status:** DONE 2026-11-08
**Branch:** `feature/TASK-0186-dashboard-delivery-observability`
**Created:** 2026-11-08

## Проблема

`upcp-dev` (nginx `:3073`) разворачивается из `docker-compose.stage.yml`
под проектом `upcp-dev` **без профиля `observability`**. В стеке только
app/db/redis/frontend/nginx:

- app отдаёт `/metrics` (проверено: 725 строк `upcp_*` на `:38083`);
- ни один Prometheus его не скрейпит;
- OTLP-экспортер ретраит в пустоту (в env есть endpoint, коллектора нет).

Контуры есть только у `upcp` (`:3072`, порты 39090/33000/3100/3200) и
`upcp-stage` (`:3070`, 39093/33002/3102/3202). Метрики dev-деплоя не
попадают ни в один из них.

## Решение

1. Параметризовать в `docker-compose.stage.yml`:
   - конфиг Prometheus: `${UPCP_PROMETHEUS_CONFIG:-prometheus-stage.yml}`;
   - метку коллектора: `${OTEL_DEPLOYMENT_ENVIRONMENT:-stage}`.
2. `deploy:dev` включает `--profile observability` и задаёт отдельные
   порты контура (не пересекаются с local/test/stage):

| Сервис | local `upcp` | test | stage | **dev-деплой** |
|--------|--------------|------|-------|----------------|
| Prometheus | 39090 | 39091 | 39093 | **39096** |
| Grafana | 33000 | 33001 | 33002 | **33003** |
| Loki | 3100 | 3101 | 3102 | **3103** |
| Tempo | 3200 | 3201 | 3202 | **3203** |
| OTLP gRPC/HTTP | 4317/4318 | 4319/4320 | 4321/4322 | **4323/4324** |
| Alertmanager | 39094 | — | 39095 | **39097** |

3. Dev-деплой использует `prometheus-dev.yml` (`environment: dev`),
   коллектор получает `OTEL_DEPLOYMENT_ENVIRONMENT=dev`.
4. Контракт-тесты: профиль включён в deploy:dev, конфиг env-driven,
   порты dev-деплоя не пересекаются с тремя существующими контурами.
5. Документация: `docs/11-docker-and-ports.md`, `docs/ops/observability-stack.md`.

## Acceptance Criteria

- [x] **AC1** `docker-compose.stage.yml`: конфиг Prometheus и метка
      окружения env-driven; дефолты остаются stage.
- [x] **AC2** `deploy:dev`: `--profile observability`, порты 39096/33003/
      3103/3203/4323/4324/39097, `UPCP_PROMETHEUS_CONFIG=prometheus-dev.yml`,
      `OTEL_DEPLOYMENT_ENVIRONMENT=dev`.
- [x] **AC3** Контракт-тесты red → green; порты dev-деплоя уникальны.
- [x] **AC4** Живая проверка: Prometheus `:39096` targets `upcp-app` up;
      `upcp_http_requests_total` растёт после запроса к `:3073`;
      Grafana `:33003` отвечает; трейс доходит до Tempo.
- [x] **AC5** Документация и `.env.stage.example` синхронизированы.

## Test design (red → green)

`backend/tests/test_observability_configs.py`:

| # | Тест | Тип |
|---|------|-----|
| O1 | stage compose принимает `UPCP_PROMETHEUS_CONFIG` (дефолт stage) | позитив |
| O2 | метка коллектора env-driven, дефолт stage | позитив |
| O3 | `deploy:dev` содержит `--profile observability` и порты контура | позитив |
| O4 | порты dev-деплоя не пересекаются с local/test/stage | граница |
| O5 | `deploy:dev` использует `prometheus-dev.yml` и `environment=dev` | позитив |

## Evidence

- `deploy:dev` pipeline 571 — **success**; в проекте `upcp-dev` подняты
  13 контейнеров, включая prometheus/grafana/loki/tempo/otel-collector/
  alertmanager/postgres-exporter/redis-exporter.
- Prometheus `:39096`: targets `upcp-app`, `upcp-postgres`, `upcp-redis` —
  **up**, `environment="dev"`; `upcp_otel`/`prometheus` — up.
- Метрики растут: `sum(upcp_http_requests_total{environment="dev"})`
  12 → 13 после 5 запросов к `:3073`; серии 200/401/404/422, surface
  `web`/`public`; присутствуют `upcp_auth_attempts_total` (1),
  `upcp_tasks_active` (10), `upcp_db_pool_connections` (3),
  `upcp_redis_operations_total` (1).
- Grafana `:33003` — 200, 4 provisioned dashboards, datasources
  prometheus/loki/tempo; Alertmanager `:39097/-/ready` — 200.
- Loki `:3103/ready` — 200, label `service_name=upcp-backend`;
  Tempo `:3203/ready` — 200, `/api/search` отдаёт 5 трейсов
  `service.name=upcp-backend`.
- Контракт-тесты `test_observability_configs.py` — 28 passed.
- MR !116 merged; CHANGELOG + docs/11 + docs/ops §8.3 обновлены.
