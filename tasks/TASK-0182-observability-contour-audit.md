# TASK-0182 — Аудит адекватности контура наблюдаемости (дашборды, алерты, метрики)

**Spec:** mini-spec (AC ниже). Запрос владельца 2026-11-07: протестировать
дашборды Grafana — работоспособность, полноту, правильность и логику, все ли
виджеты работают; смоделировать нагрузку и сценарии и убедиться, что контур
реагирует ожидаемо.

**Status:** AUDIT DONE (2026-11-07) — фиксы не начаты (план ниже)
**Branch:** audit выполнен на `feature/TASK-0181-dev-observability`
**Created:** 2026-11-07

## Метод (evidence-based)

- Инвентаризация: 5 дашбордов (`observability/grafana/dashboards/test/*.json`),
  36 панелей, все target-запросы; `alerts.yml` (8 правил).
- Живой контур dev (проект `upcp`): Prometheus 39090, Grafana 33000, Loki 3100,
  Tempo 3200, collector 4317/4318; `datasource` UID сверены с `/api/datasources`.
- Каждый panel-запрос прогнан через Prometheus API **до и после** нагрузки;
  путь Grafana проверен через `/api/ds/query` (как это делает панель).
- Нагрузка: 70 запросов микса (`/auth/login`, `/auth/setup`, `/api/v1/*`,
  404-путь) при 8 воркерах (~158 rps) + серия до срабатывания rate limit;
  трафик и 429 — реальные.
- Сценарий отказа: `docker stop upcp-app-1` на ~95 c → проверка `up=0`,
  `AppDown`, восстановление.
- Браузерная проверка (Playwright headless): все 5 дашбордов, по каждой панели
  статус рендера, консольные ошибки/упавшие запросы.

## Что работает (verified)

- Все 5 дашбордов provisioned и рендерятся: 36/36 панелей, **0 console/request
  errors**; datasource UID разрешаются, включая жёстко зашитый в overview
  `PBFA97CFB590B2093` (совпал с выданным Grafana).
- Scrape targets: `upcp-app`, `upcp-otel`, `prometheus` — **up**; метка
  `environment="dev"`; HTTP-метрики с `handler/status/surface`:
  наблюдались 401/404/409/422, p95 = 0.485s, in-progress вернулся к 0.
- Трейсы: 123 спана по трафику микса (`service.name=upcp-backend`) в Tempo.
- `AppDown`: при остановке приложения → `up{job="upcp-app"}=0` → правило
  **firing** (1m `for`), после старта — снято, приложение healthy.
- `HighMemoryUsage` опирается на существующую метрику
  `process_resident_memory_bytes` — рабочее.

## Находки

| # | Sev | Находка | Доказательство |
|---|-----|---------|----------------|
| F1 | **High** | 3 алерта не могут сработать: `alerts.yml` использует `http_requests_total` и `http_request_duration_seconds_bucket` без префикса `upcp_` → 0 серий (у приложения `upcp_*` = 2 и 22). Мёртвые: `HighErrorRate`, `VeryHighErrorRate`, `HighLatencyP95` | Prometheus API: 0 vs 2 / 0 vs 22 серий; `health=ok`, state всегда `inactive` |
| F2 | **High** | Нет доставки алертов: в prometheus-конфигах нет `alerting:`/Alertmanager; в Grafana 0 provisioned alert-rules (`[]`). AppDown «сработал», но уведомить некому | `grep alertmanager` — пусто; `/api/v1/provisioning/alert-rules` → `[]` |
| F3 | **High** | 429 от rate limit не видны в контуре: клиенты получили 14×429, в `upcp_http_requests_total` статуса 429 **нет**, `upcp_rate_limit_hits_total` — 0 серий, в Tempo нет 429-спанов. Причина: `RateLimitMiddleware` добавляется последним → внешний, отвечает до Metrics/Tracing | микса запросов: 429 ×14 у клиента, 0 в метриках; `grep` — счётчик нигде не инкрементируется; Tempo — нет спанов 429 |
| F4 | Medium | 8 метрик объявлены, но никогда не эмитятся: `tasks_active`, `heartbeat_total`, `auth_attempts_total`, `claims_total`, `evidence_uploads_total`, `db_pool_connections`, `redis_operations_total`, `rate_limit_hits_total`. Панели на них пусты **навсегда** (8 панелей) | `grep` вне `metrics.py` = 0 ссылок; после 7 попыток логина `upcp_auth_attempts_total` = 0 серий; DB pool = 0 |
| F5 | Medium | Панели «Error Rate» показывают `No data`, а не 0%, когда 5xx нет (деление на пустой вектор) — 3 дашборда | браузер: overview/performance/chaos `Error Rate (%) -> No data` при живом трафике |
| F6 | Medium | Логи в Loki не поступают: приложение пишет только stdout, OTLP-логов нет; Loki пуст (`labels` пусто, streams 0). Конфиг `tracesToLogsV2` в Grafana ссылается в пустоту | `GET /loki/api/v1/labels` → `{}`; query_range за 1h → 0 streams |
| F7 | Medium | 3 алерта опираются на несуществующие экспортеры: `pg_up`, `pg_stat_activity_count`, `redis_up` = 0 серий; postgres/redis exporter нет ни в одном compose → `DatabaseDown`, `HighDBConnections`, `RedisDown` не сработают никогда | Prometheus API: 0 серий по всем трём |
| F8 | Low | Панель «GC Duration» — Go-метрики (`go_gc_duration_seconds_*`) в Python-приложении: всегда `No data`. «Goroutines (if applicable)» спасает `or`, но семантика вводит в заблуждение | browser: `GC Duration -> No data`; метрик `go_*` в `/metrics` нет |
| F9 | Low | Дашборд Security (5 панелей) — источник Pushgateway, которого нет в dev/stage. Папка/заголовки «UPCP Test» в dev; chaos/performance дублируют наборы панелей | browser: security 5/5 `No data`; dev-конфиг без pushgateway |
| F10 | Low | Документация завышает: `docs/ops/observability-stack.md` §7.2 перечисляет `upcp_tasks_active`, `upcp_claims_total` и др. как «key application metrics», хотя они не эмитятся | §7.2 vs фактические `/metrics` |

Итог по панелям: **36 панелей, 19 пусты** после нагрузки; из них 11 — из-за
неэмитируемых метрик (F4), 1 — Go-метрика (F8), 5 — security/pushgateway (F9),
2 — следствие F3/F5.

## План фиксов (TDD, по приоритету)

1. **F1** — привести `alerts.yml` к реальным именам (`upcp_http_requests_total`,
   `upcp_http_request_duration_seconds_bucket`); контракт-тест: каждое правило
   должно ссылаться только на метрики из `/metrics` (список-фикстура).
2. **F2** — минимальная доставка: Alertmanager в контур (compose + prometheus
   `alerting:`) **или** Grafana unified alerting с contact point; контракт-тест
   на наличие `alerting:`/provisioned rule.
3. **F3** — сделать rate-limit наблюдаемым: инкремент
   `upcp_rate_limit_hits_total{endpoint}` в middleware + регистрация
   Metrics/Tracing **вне** RateLimit (или учёт 429 в метриках); тест на 429
   серию и счётчик.
4. **F4** — либо инструментировать недостающие метрики (DB pool sampler, redis
   ops, claims/heartbeats в сервисах, auth attempts в auth-слое), либо убрать
   мёртвые панели; тест на эмиссию каждой используемой метрики.
5. **F5** — `or vector(0)` в error-rate выражениях (3 дашборда) + тест
   «нет 5xx → 0, не пусто».
6. **F6** — OTLP-логи приложения в collector (logging handler) + панель логов
   в дашборде; либо явно зафиксировать Loki как зарезервированный.
7. **F7** — добавить postgres/redis exporters (с метриками для алертов) или
   удалить нерабочие правила.
8. **F8–F10** — чистка: убрать Go-панели, вынести security-дашборд под профиль
   test, синхронизировать §7.2 с фактом.

## Отклонения / out of scope

- Фиксы не реализованы в этой задаче: аудит + план. Реализация — отдельным
  заходом (TDD), после подтверждения приоритета владельцем.
- Нагрузка — синтетическая (HTTP-микс), без Locust-профилей: для проверки
  видимости метрик/трейсов/429 достаточно; perf-SLO не пересматривались.
- Контур dev после аудита оставлен запущенным (это результат TASK-0181).
