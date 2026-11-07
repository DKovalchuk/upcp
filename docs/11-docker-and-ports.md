# Docker and Ports

External ports are intentionally non-standard and configured via `.env.*` files.

## Port Variables

All external-facing ports use `UPCP_PORT_*` prefix:

| Variable | Dev | Test | Stage | Default |
|----------|-----|------|-------|---------|
| `UPCP_PORT_FRONTEND` | 3072 | 3071 | 3070 | 3070 |
| `UPCP_PORT_BACKEND` | 38080 | 38082 | 38081 | 38081 |
| `UPCP_PORT_POSTGRES` | 35432 | 35434 | 35433 | 35433 |
| `UPCP_PORT_REDIS` | 36380 | — | 36382 | 36380 |
| `UPCP_PORT_PROMETHEUS` | 39090 | 39091 | 39093 | 39090 |
| `UPCP_PORT_PUSHGATEWAY` | — | 39092 | — | — |
| `UPCP_PORT_GRAFANA` | 33000 | 33001 | 33002 | 33000 |
| `UPCP_PORT_LOKI` | 3100 | 3101 | 3102 | 3100 |
| `UPCP_PORT_TEMPO` | 3200 | 3201 | 3202 | 3200 |
| `UPCP_PORT_OTEL_GRPC` | 4317 | 4319 | 4321 | 4317 |
| `UPCP_PORT_OTEL_HTTP` | 4318 | 4320 | 4322 | 4318 |
| `UPCP_PORT_ALERTMANAGER` | 39094 | — | 39095 | 39094 |

Contour values live in `.env.example` (dev, TASK-0181), `.env.stage.example`
(stage, TASK-0180) and the test stack defaults — they are disjoint, so all
three stacks can run simultaneously.

## Environment Files

| File | Purpose |
|------|---------|
| `.env.dev` | Dev environment ports |
| `.env.test` | Test environment ports |
| `.env.stage` | Stage ports + secret — **untracked**, create from `.env.stage.example` (TASK-0167) |

**To change a port:** edit the `.env.*` file. Docker Compose picks it up on next `up`.

## Usage

```bash
# Start with specific env file
docker compose --env-file .env.dev up -d

# Override individual port
UPCP_PORT_FRONTEND=4000 docker compose --env-file .env.dev up -d

# Verify resolved ports
docker compose --env-file .env.dev config
```

## Dev Environment Ports (Reference)

| Service | Internal Port | External Default | Env Variable |
|---|---:|---:|---|
| App/API/UI | 8080 | 38080 | `UPCP_PORT_BACKEND` |
| PostgreSQL | 5432 | 35432 | `UPCP_PORT_POSTGRES` |
| Redis | 6379 | 36380 | `UPCP_PORT_REDIS` |
| Prometheus | 9090 | 39090 | `UPCP_PORT_PROMETHEUS` |
| Grafana | 3000 | 33000 | `UPCP_PORT_GRAFANA` |
| Loki | 3100 | 3100 | `UPCP_PORT_LOKI` |
| Tempo | 3200 | 3200 | `UPCP_PORT_TEMPO` |
| OTel Collector (gRPC / HTTP) | 4317 / 4318 | 4317 / 4318 | `UPCP_PORT_OTEL_GRPC` / `UPCP_PORT_OTEL_HTTP` |
| Alertmanager | 9093 | 39094 | `UPCP_PORT_ALERTMANAGER` |
| Frontend (nginx) | 80 | 3072 | `UPCP_PORT_FRONTEND` |

Postgres/Redis exporters (`postgres-exporter:9187`, `redis-exporter:9121`)
are internal-only — Prometheus scrapes them on the compose network, no host
port is published.

## Rules

- External services bind to `127.0.0.1` by default;
- Do not expose services to LAN unless explicitly needed;
- Internal container ports may remain standard;
- If a port conflicts, change only the external port in `.env.*`.

## Credentials

See [ENVIRONMENTS.md](./ENVIRONMENTS.md) for login/password for each environment.

## Observability

Observability services are optional and use Docker profile:

```bash
# dev (root compose) — TASK-0181/0182: prometheus/grafana/loki/tempo/
# otel-collector/alertmanager + postgres/redis exporters
# (root .env is auto-loaded; add --env-file .env.dev if you keep one)
docker compose --profile observability up -d

# stage (TASK-0180) — unset shell UPCP_PORT_*/GRAFANA_ADMIN_PASSWORD first:
# the launcher's root .env would otherwise override .env.stage at compose
# interpolation (precedence: OS env > --env-file > compose-dir .env)
env -u UPCP_PORT_PROMETHEUS -u UPCP_PORT_GRAFANA -u GRAFANA_ADMIN_PASSWORD \
  -u UPCP_SECRET_KEY docker compose -f docker-compose.stage.yml \
  --env-file .env.stage --profile observability \
  up -d prometheus grafana loki tempo otel-collector
```
