# Observability Stack — Setup

> Project: UPCP | Stack: OpenTelemetry, Prometheus, Grafana, Loki, Tempo

## 1. Architecture

```
┌──────────┐     ┌───────────────────┐     ┌────────────┐
│   app    │────▶│  OTel Collector   │────▶│ Prometheus │
│ (FastAPI)│     │   (receiver)      │     │  (metrics) │
└──────────┘     └────────┬──────────┘     └────────────┘
                          │
                   ┌──────▼──────┐     ┌────────────┐
                   │    Loki     │     │   Tempo    │
                   │   (logs)    │     │  (traces)  │
                   └─────────────┘     └────────────┘
                          │                  │
                   ┌──────▼──────────────────▼──┐
                   │         Grafana             │
                   │    (dashboards)             │
                   └─────────────────────────────┘
```

## 2. OpenTelemetry Collector

### 2.1 Configuration

File: `observability/otel-collector-config.yaml`

```yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317
      http:
        endpoint: 0.0.0.0:4318

exporters:
  prometheus:
    endpoint: "0.0.0.0:8889"
    namespace: upcp
    const_labels:
      # one config serves all stacks; dev/test/stage set the variable
      environment: ${env:OTEL_DEPLOYMENT_ENVIRONMENT:-test}

  otlphttp/loki:
    # Native OTLP = HTTP on Loki's MAIN port (/otlp → /v1/logs); the
    # gRPC-4317 receiver does not exist in grafana/loki:3.4.2 and a
    # top-level `otlp:` config key fails -verify-config (TASK-0151).
    endpoint: http://loki:3100/otlp

  otlp/tempo:
    endpoint: tempo:4317
    tls:
      insecure: true

processors:
  batch:
    timeout: 5s
    send_batch_size: 1000

  attributes:
    actions:
      - key: service.name
        value: upcp
        action: upsert
      - key: deployment.environment
        value: ${env:OTEL_DEPLOYMENT_ENVIRONMENT:-test}
        action: upsert

service:
  pipelines:
    metrics:
      receivers: [otlp]
      processors: [batch, attributes]
      exporters: [prometheus]
    traces:
      receivers: [otlp]
      processors: [batch, attributes]
      exporters: [otlp/tempo]
    logs:
      receivers: [otlp]
      processors: [batch, attributes]
      exporters: [otlphttp/loki]
```

### 2.2 Docker Compose

```yaml
otel-collector:
  image: otel/opentelemetry-collector-contrib:latest
  command: ["--config", "/etc/otel/config.yaml"]
  volumes:
    - ./observability/otel-collector-config.yaml:/etc/otel/config.yaml:ro
  ports:
    - "4317:4317"   # gRPC
    - "4318:4318"   # HTTP
    - "8889:8889"   # Prometheus export
  profiles:
    - observability
```

## 3. Prometheus

### 3.1 Scrape config

File: `observability/prometheus.yml`

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: "upcp-app"
    static_configs:
      - targets: ["app:8000"]
    metrics_path: /metrics

  - job_name: "upcp-otel"
    static_configs:
      - targets: ["otel-collector:8889"]

  - job_name: "upcp-redis"
    static_configs:
      - targets: ["redis-exporter:9121"]

  - job_name: "upcp-postgres"
    static_configs:
      - targets: ["postgres-exporter:9187"]
```

### 3.2 Docker Compose

```yaml
prometheus:
  image: prom/prometheus:latest
  ports:
    - "39090:9090"
  volumes:
    - ./observability/prometheus.yml:/etc/prometheus/prometheus.yml:ro
    - promdata:/prometheus
  profiles:
    - observability
```

### 3.3 Pushgateway (security results)

Security suite runs are published to a Pushgateway and scraped into
Prometheus/Grafana (TASK-0158 — backlog §8-B, «Sec→Grafana»). Test stack:

```yaml
pushgateway:
  image: prom/pushgateway:latest
  ports:
    - "127.0.0.1:${UPCP_PORT_PUSHGATEWAY:-39092}:9091"
  profiles:
    - observability
```

Scrape job in `observability/prometheus-test.yml`:

```yaml
  - job_name: upcp-security
    static_configs:
      - targets: ["pushgateway:9091"]
```

`tests/security/runner.py` PUTs after **every** run (grouping key
`/metrics/job/upcp_security/suite/<suite>`, last push wins):

| Metric | Labels | Meaning |
|--------|--------|---------|
| `upcp_security_pass` | `suite` | 1 = no failed checks (0 = findings/infra) |
| `upcp_security_findings` | `suite`, `severity` | counts, all four severities always present |
| `upcp_security_duration_seconds` | `suite` | only when the result carries it |
| `upcp_security_timestamp` | `suite` | unix time of the push |

Push is best-effort (`PUSHGATEWAY_URL`, default
`http://127.0.0.1:39092`) — an unreachable gateway never changes the
suite exit code. Grafana dashboard: `dashboards/test/security.json`
(uid `upcp-test-security`).

### 3.3a Pushgateway (perf verdict results — dev contour)

SPEC-0035 adds a second Pushgateway to the **dev** contour (the test one
above is security-only, port 39092):

```yaml
pushgateway:
  image: prom/pushgateway:latest
  ports:
    - "127.0.0.1:${UPCP_PORT_PUSHGATEWAY:-39098}:9091"
  profiles:
    - observability
```

The `perf:verdict` CI job joins `upcp-dev_default` through the Docker Engine
API and PUTs `upcp_perf_*` gauges (grouping key
`/metrics/job/upcp_perf/profile/<profile>`); `observability/prometheus-dev.yml`
scrapes `pushgateway:9091` in job `upcp-pushgateway` with `honor_labels: true`.
Grafana renders `dashboards/dev/perf-trends.json` through the dev-only
provider. `deploy:dev` layers `docker-compose.dev.yml` over
`docker-compose.stage.yml` (pushgateway + dev dashboard mounts);
`deploy:stage` does not use the overlay, so stage gets neither. Every push step is best-effort: an unreachable contour never fails
the pipeline, and the verdict artifacts remain the source of truth.

Provisioning files under `observability/grafana/` must be world-readable
(`0644`): Grafana runs as an unprivileged user and refuses to boot with
"permission denied" on a `0600` provider file (hit live on 2026-11-13).

## 4. Grafana

### 4.1 Datasource provisioning

File: `observability/grafana/provisioning/datasources/datasources.yaml`

```yaml
apiVersion: 1

datasources:
  - name: Prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
    editable: false

  - name: Loki
    type: loki
    access: proxy
    url: http://loki:3100
    editable: false

  - name: Tempo
    type: tempo
    access: proxy
    url: http://tempo:3200
    editable: false
```

### 4.2 Dashboard provisioning

File: `observability/grafana/provisioning/dashboards/dashboards.yaml`

```yaml
apiVersion: 1

providers:
  - name: UPCP Test
    orgId: 1
    folder: UPCP Test Environment
    type: file
    disableDeletion: false
    updateIntervalSeconds: 30
    options:
      path: /etc/grafana/dashboards/test
      foldersFromFilesStructure: false

  - name: UPCP Production
    orgId: 1
    folder: UPCP Production
    type: file
    disableDeletion: false
    updateIntervalSeconds: 30
    options:
      path: /etc/grafana/dashboards/production
      foldersFromFilesStructure: false
```

Both `dashboards/test/` and `dashboards/production/` must exist on disk
(`observability/grafana/dashboards/…`, bind-mounted to
`/etc/grafana/dashboards`) — otherwise Grafana logs
`failed to walk provisioned dashboards` every update interval. The
folders are kept with `.gitkeep` placeholders; contract-tested in
`backend/tests/test_observability_configs.py` (TASK-0152).

### 4.3 Admin access

- UI: `http://localhost:<UPCP_PORT_GRAFANA>` (test env: **33001**),
  user `admin`.
- **Password is seeded once** into the grafana volume from
  `GF_SECURITY_ADMIN_PASSWORD` at first start (init-once). **Compose
  precedence: process (shell) env > `--env-file` > default** — a shell
  carrying `GRAFANA_ADMIN_PASSWORD=admin_change_me` (root `.env` loaded
  by the launcher) overrides `.env.test`'s `admin_test` at
  interpolation; both paths probed live (TASK-0152): leak-seeded →
  `admin_change_me` 200, clean env (`env -u …` + volume reset) →
  `admin_test` 200. Reset:
  `docker volume rm <compose-project>_grafana-test-data` (grafana
  restarts, re-seeds, dashboards re-provision from the files above).

## 5. Loki

### 5.1 Configuration

File: `observability/loki-config.yaml`

```yaml
auth_enabled: false

server:
  http_listen_port: 3100

common:
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    kvstore:
      store: inmemory

schema_config:
  configs:
    - from: 2024-01-01
      store: tsdb
      object_store: filesystem
      schema: v13
      index:
        prefix: index_
        period: 24h
```

### 5.2 Docker Compose

```yaml
loki:
  image: grafana/loki:latest
  volumes:
    - ./observability/loki-config.yaml:/etc/loki/config.yaml:ro
    - lokidata:/loki
  ports:
    - "3100:3100"
  profiles:
    - observability
```

## 6. Tempo

### 6.1 Configuration

File: `observability/tempo-config.yaml`

```yaml
server:
  http_listen_port: 3200

distributor:
  receivers:
    otlp:
      protocols:
        grpc:
          endpoint: 0.0.0.0:4317

storage:
  trace:
    backend: local
    local:
      path: /var/tempo/traces
    wal:
      path: /var/tempo/wal
```

### 6.2 Docker Compose

```yaml
tempo:
  image: grafana/tempo:latest
  command: ["-config.file=/etc/tempo/config.yaml"]
  volumes:
    - ./observability/tempo-config.yaml:/etc/tempo/config.yaml:ro
    - tempodata:/var/tempo
  ports:
    - "3200:3200"
    - "4317:4317"
  profiles:
    - observability
```

## 7. Application Instrumentation

### 7.1 Python (FastAPI)

```python
# src/upcp/telemetry.py
from opentelemetry import trace, metrics
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk.trace.export import BatchSpanProcessor

def setup_telemetry(service_name: str, otlp_endpoint: str):
    # Traces
    tracer_provider = TracerProvider()
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint))
    )
    trace.set_tracer_provider(tracer_provider)

    # Metrics
    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=otlp_endpoint)
    )
    meter_provider = MeterProvider(metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)
```

### 7.2 Key Application Metrics

| Metric | Labels | Emitted by (TASK-0182) |
|--------|--------|------------------------|
| `upcp_http_requests_total` | `method`, `handler`, `status`, `surface` | metrics middleware (429 included) |
| `upcp_http_request_duration_seconds` | `method`, `handler`, `surface` | metrics middleware |
| `upcp_http_requests_in_progress` | `method` | metrics middleware |
| `upcp_auth_attempts_total` | `result` (success / invalid_credentials / account_locked) | `AuthService.login` |
| `upcp_claims_total` | `result` (success / conflict / not_found) | `WorkflowService.claim` |
| `upcp_heartbeat_total` | `status` (success / conflict / not_claimed) | `WorkflowService.heartbeat` |
| `upcp_evidence_uploads_total` | `file_type` | `EvidenceService.upload_file` |
| `upcp_rate_limit_hits_total` | `endpoint` (normalized path) | IP-floor + surface limiters |
| `upcp_redis_operations_total` | `operation`, `result` | rate-limiter Redis calls |
| `upcp_db_pool_connections` | `state` (checked_out / checked_in / overflow) | 15s pool sampler |
| `upcp_tasks_active` | `status` | 30s task-status sampler |
| `upcp_auth_subject_rejections_total`, `upcp_auth_token_denials_total`, `upcp_rbac_denials_total`, `upcp_agent_scope_denials_total` | reason/action/scope | auth blankets |

Before TASK-0182 eight of these were declared but never written, so their
panels were permanently empty.

## 7.3 Alerting (TASK-0182)

`observability/alerts.yml` is evaluated by Prometheus and forwarded to
Alertmanager (`alertmanager.yml`, UI/API on `UPCP_PORT_ALERTMANAGER`):

- rules use the exported `upcp_*` names (three rules were dead on unprefixed
  names), while `pg_up` / `pg_stat_activity_count` / `redis_up` are backed by
  the `postgres-exporter` / `redis-exporter` services in the contour;
- `AppDown` inhibits the error-rate/latency rules for the same `environment`
  (one page, not four);
- no external pager is wired yet — firing alerts are grouped and visible in
  the Alertmanager API (`/api/v2/alerts`); add a receiver (`webhook_configs`,
  `slack_configs`, …) to deliver them.

## 8. Launch

```bash
# App only
docker compose up -d

# With full observability stack (dev)
docker compose --profile observability up -d

# Verify endpoints
curl http://localhost:39090/api/v1/status/config  # Prometheus
curl http://localhost:33000/api/health             # Grafana
curl http://localhost:3100/ready                   # Loki
curl http://localhost:3200/ready                   # Tempo
curl http://localhost:39094/-/ready                # Alertmanager
```

### 8.1 Stage environment (TASK-0180)

The stage stack (`docker-compose.stage.yml`, project `upcp-stage`) carries the
same five services under the `observability` profile. `deploy:stage` keeps the
profile off; `deploy:dev` reuses the same compose file under the `upcp-dev`
project **with** the profile (TASK-0188). Profiled containers survive a
deploy-style `up -d --remove-orphans` (verified 2026-11-06):

```bash
# start (env-precedence: unset shell values BEFORE --env-file — see docs/11)
env -u UPCP_PORT_PROMETHEUS -u UPCP_PORT_GRAFANA -u GRAFANA_ADMIN_PASSWORD \
  -u UPCP_SECRET_KEY docker compose -f docker-compose.stage.yml \
  --env-file .env.stage --profile observability \
  up -d prometheus grafana loki tempo otel-collector

# verify (stage ports)
curl http://localhost:39093/-/ready                 # Prometheus
curl http://localhost:33002/api/health              # Grafana (admin/admin_stage)
curl http://localhost:3102/ready                    # Loki
curl http://localhost:3202/ready                    # Tempo
```

Stage specifics:

- scrape config: `observability/prometheus-stage.yml` (label
  `environment: stage`, no pushgateway job — stage runs no security suites);
- app → collector: `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317`
  in the `app` service; traces reach Tempo only after the image build that
  ships `opentelemetry-exporter-otlp-proto-grpc` (until then the app logs
  `OTLP exporter not installed, using console` — TASK-0180 deviation);
- Grafana password is seeded once per volume (`admin_stage` default);
  reset via `docker volume rm upcp-stage_grafana-stage-data`.

### 8.2 Dev environment (TASK-0181)

The root `docker-compose.yml` (project `upcp`) carries the same five services
under `observability`, on dev ports — disjoint from test and stage so all
three stacks run side by side (SPEC-0024):

```bash
# start (root .env is auto-loaded; plain `up -d` never starts the contour)
docker compose --profile observability up -d

# verify (dev ports)
curl http://localhost:39090/-/ready                 # Prometheus
curl http://localhost:33000/api/health              # Grafana (admin/admin_change_me)
curl http://localhost:3100/ready                    # Loki
curl http://localhost:3200/ready                    # Tempo
curl http://localhost:39094/-/ready                 # Alertmanager
curl http://localhost:39094/api/v2/alerts           # firing/pending alerts
```

Dev specifics:

- scrape config: `observability/prometheus-dev.yml` (label `environment: dev`,
  `alerting:` → `alertmanager:9093`, exporter jobs `upcp-postgres` /
  `upcp-redis`; no pushgateway job — dev runs no security suites);
- app → collector: `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317`;
  unlike `stage`/`test`, dev runs with `UPCP_ENV=local`, so `tracing.py`
  selects the OTLP exporter **because the endpoint is set** (opt-in, verified
  live: `service.name=upcp-backend` spans land in Tempo). The same endpoint
  enables OTLP **logs** (`setup_logging` → collector → Loki,
  `service_name=upcp-backend`); `OTEL_LOGS_EXPORTER=none` disables them.
  The image must ship `opentelemetry-exporter-otlp-proto-grpc` — rebuild with
  `docker compose build app` after pulling requirements changes; otherwise the
  app logs `OTLP exporter not installed, using console`;
- collector labels: `OTEL_DEPLOYMENT_ENVIRONMENT: dev` (the shared
  `otel-collector-config.yaml` expands `${env:…:-test}`);
- exporters: `postgres-exporter` / `redis-exporter` (internal only) back the
  DB/Redis alert rules and `pg_up` / `redis_up`;
- Grafana: shared dashboards live in `dashboards/common` (provider
  `common.yaml`); the Pushgateway-backed security dashboard stays in
  `dashboards/test` and is mounted by the test stack only. Panels resolve
  datasources through the dashboard variables `${prometheus_ds}` /
  `${loki_ds}` — no hardcoded uids (custom uids in provisioning break
  existing volumes with "data source not found");
- volumes: `prometheus-dev-data` / `grafana-dev-data` / `loki-dev-data` /
  `tempo-dev-data` / `alertmanager-dev-data`; reset Grafana with
  `docker volume rm upcp_grafana-dev-data`.

### 8.3 Deployed dev environment (TASK-0188)

The CI-deployed dev stack (`upcp-dev`, nginx `:3073`) runs from
`docker-compose.stage.yml` under its own project. Before TASK-0188 it exposed
`/metrics` on `app:8080` but had **no Prometheus scraping it** — the contour
was unreachable. `deploy:dev` now starts the profile with dedicated ports:

```bash
# what deploy:dev runs (project/ports come from the CI job variables)
COMPOSE_PROJECT_NAME=upcp-dev \
UPCP_PROMETHEUS_CONFIG=prometheus-dev.yml \
OTEL_DEPLOYMENT_ENVIRONMENT=dev \
UPCP_PORT_PROMETHEUS=39096 UPCP_PORT_GRAFANA=33003 \
UPCP_PORT_LOKI=3103 UPCP_PORT_TEMPO=3203 \
UPCP_PORT_OTEL_GRPC=4323 UPCP_PORT_OTEL_HTTP=4324 \
UPCP_PORT_ALERTMANAGER=39097 \
  docker compose -f docker-compose.stage.yml --profile observability up -d

# verify
curl http://localhost:39096/-/ready                 # Prometheus
curl http://localhost:39096/api/v1/targets          # upcp-app must be "up"
curl http://localhost:33003/api/health              # Grafana (GRAFANA_ADMIN_PASSWORD)
curl http://localhost:3103/ready                    # Loki
curl http://localhost:3203/ready                    # Tempo
```

Details:

- scrape config: `observability/prometheus-dev.yml` (label `environment: dev`,
  same jobs as local dev: app, collector, postgres/redis exporters);
- collector label: `OTEL_DEPLOYMENT_ENVIRONMENT=dev`;
- Grafana admin password comes from the masked `GRAFANA_ADMIN_PASSWORD` CI
  variable; with it unset the compose default (`admin_stage`) applies — set
  the variable for the dev project instead of relying on the default;
- volumes are per-project (`upcp-dev_prometheus-stage-data`, …) — they do
  not mix with `upcp-stage` or the local `upcp` stack;
- the app image bakes code at build time; a metrics change reaches `:3073`
  only after the next `build:backend` + `deploy:dev` pipeline.

## 9. Ports (observability)

| Service | Port | Purpose |
|--------|------|-----------|
| OTel Collector | 4317 | gRPC receiver |
| OTel Collector | 4318 | HTTP receiver |
| OTel Collector | 8889 | Prometheus metrics |
| Prometheus | 39090 | UI + API |
| Pushgateway | 39092 | Security run results ingest (test) |
| Grafana | 33000 | UI |
| Loki | 3100 | Log API |
| Tempo | 3200 | Trace API |
| Alertmanager | 39094 | Alert delivery (dev), 39095 (stage) |
| postgres-exporter / redis-exporter | 9187 / 9121 | internal-only scrape targets |

Stage host bindings (loopback only, `UPCP_PORT_*` → see docs/11):

| Service | Dev | Test | Stage |
|---------|-----|------|-------|
| Prometheus | 39090 | 39091 | 39093 |
| Grafana | 33000 | 33001 | 33002 |
| Loki | 3100 | 3101 | 3102 |
| Tempo | 3200 | 3201 | 3202 |
| OTel gRPC / HTTP | 4317 / 4318 | 4319 / 4320 | 4321 / 4322 |
| Alertmanager | 39094 | — | 39095 |
