# Docker and Ports

External ports are intentionally non-standard and configured via `.env.*` files.

## Port Variables

All external-facing ports use `UPCP_PORT_*` prefix:

| Variable | Dev (local) | Test | Stage | Dev deploy (`upcp-dev`) | Default |
|----------|-------------|------|-------|--------------------------|---------|
| `UPCP_PORT_FRONTEND` | 3072 | 3071 | 3070 | 3073 | 3070 |
| `UPCP_PORT_BACKEND` | 38080 | 38082 | 38081 | 38083 | 38081 |
| `UPCP_PORT_POSTGRES` | 35432 | 35434 | 35433 | 35435 | 35433 |
| `UPCP_PORT_REDIS` | 36380 | — | 36382 | 36384 | 36380 |
| `UPCP_PORT_PROMETHEUS` | 39090 | 39091 | 39093 | 39096 | 39090 |
| `UPCP_PORT_PUSHGATEWAY` | — | 39092 | — | — | — |
| `UPCP_PORT_GRAFANA` | 33000 | 33001 | 33002 | 33003 | 33000 |
| `UPCP_PORT_LOKI` | 3100 | 3101 | 3102 | 3103 | 3100 |
| `UPCP_PORT_TEMPO` | 3200 | 3201 | 3202 | 3203 | 3200 |
| `UPCP_PORT_OTEL_GRPC` | 4317 | 4319 | 4321 | 4323 | 4317 |
| `UPCP_PORT_OTEL_HTTP` | 4318 | 4320 | 4322 | 4324 | 4318 |
| `UPCP_PORT_ALERTMANAGER` | 39094 | — | 39095 | 39097 | 39094 |

Contour values live in `.env.example` (local dev, TASK-0181),
`.env.stage.example` (stage, TASK-0180), the test stack defaults, and the
`deploy:dev` CI variables (TASK-0188) — all four sets are disjoint, so every
stack can run simultaneously.

## Environment Files

| File | Purpose |
|------|---------|
| `.env.dev` | Dev environment ports |
| `.env.test` | Test environment ports |
| `.env.stage` | Stage ports + secret — **untracked**, create from `.env.stage.example` (TASK-0167) |

**To change a port:** edit the `.env.*` file. Docker Compose picks it up on next `up`.

## Data paths (deploy environments)

Compose bind sources are resolved by the **host** docker daemon. CI deploy
jobs clone into the runner build directory (`/builds/<...>`), so a relative
data path lives inside the checkout and the next clone deletes it — postgres
re-runs `initdb` and the environment starts empty (stage/dev wiped
2026-11-06, dev again 2026-11-07 — TASK-0183).

Deployed environments therefore use an absolute durable host root:
**`/var/lib/upcp/data`**.

| Variable | deploy:dev | deploy:stage |
|----------|------------|--------------|
| `UPCP_DATA_POSTGRES` | `/var/lib/upcp/data/postgres-dev` | `/var/lib/upcp/data/postgres-stage` |
| `UPCP_DATA_REDIS` | `/var/lib/upcp/data/redis-dev` | `/var/lib/upcp/data/redis-stage` |

- The directories are created by Docker on first start; the official
  postgres/redis images fix ownership in their entrypoints (run as root
  before dropping privileges), so no manual `chown` is needed.
- Both deploy jobs run a pre-flight check and **fail before `up -d`** if the
  path is relative or under `/builds`.
- Local runs keep the compose defaults (`./data/postgres-stage`,
  `./data/redis-stage`) — nothing changes for `docker compose up` in the
  working tree.

One-off migration of an existing data dir (stop the environment first):

```bash
docker run --rm \
  -v /home/dmitry/sources/upcp/data/postgres-stage:/src:ro \
  -v /var/lib/upcp/data:/dst \
  alpine sh -c 'mkdir -p /dst && cp -a /src /dst/postgres-stage'
# same pattern for redis-stage / *-dev
```

## Deployed dev observability (TASK-0188)

`deploy:dev` runs `docker-compose.stage.yml` under the `upcp-dev` project
**with** `--profile observability`. The contour uses dedicated ports so it can
run next to the local `upcp` stack and `upcp-stage`:

| Service | Port |
|---------|------|
| Prometheus | 39096 |
| Grafana | 33003 |
| Loki | 3103 |
| Tempo | 3203 |
| OTel gRPC / HTTP | 4323 / 4324 |
| Alertmanager | 39097 |

Prometheus mounts `observability/prometheus-dev.yml` (label
`environment: dev`) via `UPCP_PROMETHEUS_CONFIG`; the collector gets
`OTEL_DEPLOYMENT_ENVIRONMENT=dev`. See
`docs/ops/observability-stack.md` §8.3.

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
