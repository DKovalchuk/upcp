"""Observability config contracts — SPEC-0024 follow-up / TASK-0151 (red → green).

Finding (TASK-0140): collector→loki:4317 connection-refused; a top-level
``otlp:`` block is rejected by loki 3.4.2 (``field otlp not found in type
loki.ConfigWrapper``) — it was reverted to a "healthy" state while the
collector kept retrying a dead endpoint forever.

Empirical ground truth for grafana/loki:3.4.2 (TASK-0151):
- the native OTLP receiver is served on the **main HTTP port** at
  ``/otlp/v1/logs`` (ingest errors are returned, i.e. the path parses
  requests — a stale-timestamp probe produced a real Loki 400);
- ports 4317/4318 are NOT listening (``/dev/tcp`` probe: closed);
- ``otlp:`` in loki-config.yaml fails ``-verify-config``.

Pins: the collector must export logs via OTLP/HTTP to ``/otlp`` on
Loki's main port, and loki-config must not regain a top-level ``otlp:``
key. Text-level assertions (no YAML dependency).
"""

from __future__ import annotations

import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_COLLECTOR_CFG = _ROOT / "observability" / "otel-collector-config.yaml"
_LOKI_CFG = _ROOT / "observability" / "loki-config.yaml"


def test_collector_logs_export_uses_loki_otlp_http_main_port() -> None:
    """Logs pipeline must export OTLP/HTTP to the working receiver path."""
    cfg = _COLLECTOR_CFG.read_text(encoding="utf-8")
    assert "otlphttp/loki:" in cfg, "logs exporter must be otlphttp (Loki 3.4.2 HTTP receiver)"
    assert "endpoint: http://loki:3100/otlp" in cfg, (
        "Loki 3.4.2 native OTLP lives at /otlp/v1/logs on the main HTTP port (3100) — "
        "TASK-0151; there is no separate 4317 gRPC listener"
    )
    assert "endpoint: loki:4317" not in cfg, (
        "no exporter directive may target loki's gRPC 4317 — it was "
        "connection-refused forever on loki 3.4.2 (TASK-0151); history "
        "comments mentioning the dead endpoint are allowed"
    )
    # the logs pipeline must actually reference the exporter
    logs_section = cfg.split("logs:", 1)[1] if "logs:" in cfg else ""
    assert "otlphttp/loki" in logs_section, "logs pipeline must use the otlphttp/loki exporter"


def test_loki_config_has_no_invalid_top_level_otlp_block() -> None:
    """loki 3.4.2 rejects a top-level otlp: key — guard against reintroduction."""
    lines = _LOKI_CFG.read_text(encoding="utf-8").splitlines()
    top_level_otlp = [ln for ln in lines if ln.startswith("otlp:")]
    assert not top_level_otlp, (
        "top-level otlp: fails -verify-config on grafana/loki:3.4.2 "
        "('field otlp not found in type loki.ConfigWrapper') — TASK-0151"
    )


def test_grafana_provisioning_dashboard_paths_exist() -> None:
    """Every provisioned dashboard folder must exist on disk (TASK-0152).

    Grafana walks each provider's `options.path`; a missing host dir
    (`observability/grafana/dashboards/<name>`) means the bind-mounted
    container path is missing too → provisioning walk error on startup
    (finding: `dashboards/production` never existed).
    """
    import re

    providers_dir = _ROOT / "observability" / "grafana" / "provisioning" / "dashboards"
    providers_yaml = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted(providers_dir.glob("*.yaml"))
    )
    names = re.findall(r"path:\s*/etc/grafana/dashboards/([A-Za-z0-9_-]+)", providers_yaml)
    assert names, "no provisioned dashboard paths found — provisioning yml changed shape?"

    dashboards_root = _ROOT / "observability" / "grafana" / "dashboards"
    missing = [n for n in names if not (dashboards_root / n).is_dir()]
    assert not missing, (
        f"provisioned dashboard folder(s) missing on disk: {missing} — "
        "Grafana's file provider walk-errors on startup (TASK-0152)"
    )


def _compose_service_block(compose_text: str, service: str) -> str:
    """Slice a top-level (2-space) service block out of a compose file."""
    lines = compose_text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln == f"  {service}:"), -1)
    assert start >= 0, f"service {service} missing from compose file"
    end = len(lines)
    for i in range(start + 1, len(lines)):
        ln = lines[i]
        if ln.startswith("  ") and not ln.startswith("   ") and ln.rstrip().endswith(":"):
            end = i
            break
    return "\n".join(lines[start:end])


def test_compose_test_stack_exposes_pushgateway() -> None:
    """TASK-0158: security results need a push endpoint on the test stack."""
    compose = (_ROOT / "docker-compose.test.yml").read_text(encoding="utf-8")
    block = _compose_service_block(compose, "pushgateway")
    assert "prom/pushgateway" in block, "official pushgateway image"
    assert "UPCP_PORT_PUSHGATEWAY:-39092" in block, (
        "canonical UPCP_PORT_* prefix (task-0119 contract); 39092 sits next to "
        "the test-stack prometheus 39091"
    )
    assert "observability" in block, "gateway belongs to the observability profile"
    assert ":9091" in block, "pushgateway container port 9091"


def test_prometheus_scrapes_pushgateway() -> None:
    """TASK-0158: pushed security gauges must be scraped by the test Prometheus."""
    cfg = (_ROOT / "observability" / "prometheus-test.yml").read_text(encoding="utf-8")
    assert "job_name: upcp-security" in cfg, "scrape job for upcp_security_* gauges"
    assert "- pushgateway:9091" in cfg, "job must target the compose service name"


def test_security_dashboard_exists_and_queries_gauges() -> None:
    """TASK-0158 (Sec→Grafana): provisioned dashboard over the pushed series."""
    path = _ROOT / "observability" / "grafana" / "dashboards" / "test" / "security.json"
    assert path.is_file(), "observability/grafana/dashboards/test/security.json missing"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["uid"] == "upcp-test-security", "stable uid following upcp-test-* convention"
    exprs = [t.get("expr", "") for p in data.get("panels", []) for t in p.get("targets", [])]
    assert exprs, "dashboard must have panels with promql targets"
    for metric in ("upcp_security_pass", "upcp_security_findings", "upcp_security_timestamp"):
        assert any(metric in e for e in exprs), f"no panel queries {metric}"


# ────────────────────────────────────────────────────────────────────
# TASK-0180 — observability contour for the stage stack
# ────────────────────────────────────────────────────────────────────

_STAGE_COMPOSE = _ROOT / "docker-compose.stage.yml"
_STAGE_PROM_CFG = _ROOT / "observability" / "prometheus-stage.yml"

# service → (image family, canonical port default for stage)
_STAGE_OBSERVABILITY_SERVICES = {
    "prometheus": ("prom/prometheus", "UPCP_PORT_PROMETHEUS:-39093"),
    "grafana": ("grafana/grafana", "UPCP_PORT_GRAFANA:-33002"),
    "loki": ("grafana/loki", "UPCP_PORT_LOKI:-3102"),
    "tempo": ("grafana/tempo", "UPCP_PORT_TEMPO:-3202"),
    "otel-collector": ("otel/opentelemetry-collector-contrib", "UPCP_PORT_OTEL_GRPC:-4321"),
}


def test_stage_compose_observability_services_present() -> None:
    """AC1: 5 сервисов контура под профилем observability со stage-портами.

    Бинды только на 127.0.0.1 (contract docs/11) и канонический
    префикс UPCP_PORT_* (TASK-0119). Стейдж-порты обязаны отличаться от
    dev/test — иначе два стека не поднимутся одновременно (T4).
    """
    compose = _STAGE_COMPOSE.read_text(encoding="utf-8")
    missing = []
    for service, (image, port_default) in _STAGE_OBSERVABILITY_SERVICES.items():
        block = _compose_service_block(compose, service)
        if "observability" not in block:
            missing.append(f"{service}: no observability profile")
        if image not in block:
            missing.append(f"{service}: image {image} not found")
        if port_default not in block:
            missing.append(f"{service}: stage port default missing ({port_default})")
        if "127.0.0.1" not in block:
            missing.append(f"{service}: must bind 127.0.0.1 only")
        if service in ("prometheus", "grafana", "loki", "tempo") and (
            f"{service}-stage-data" not in block
        ):
            missing.append(f"{service}: dedicated *-stage-data volume missing")
    assert not missing, missing


def test_stage_app_sets_otlp_endpoint() -> None:
    """AC2: stage-app должен слать трейсы в коллектор контура.

    tracing.py для env=stage использует OTLPSpanExporter() с default
    localhost:4317 — без явного endpoint трейсы уходят в никуда.
    """
    compose = _STAGE_COMPOSE.read_text(encoding="utf-8")
    block = _compose_service_block(compose, "app")
    assert "OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4317" in block, (
        "stage app must export OTLP/gRPC to the collector service"
    )


def test_prometheus_stage_scrapes_app_with_stage_label() -> None:
    """AC3: stage-Prometheus скрейпит app /metrics с меткой environment=stage."""
    assert _STAGE_PROM_CFG.is_file(), "observability/prometheus-stage.yml missing"
    cfg = _STAGE_PROM_CFG.read_text(encoding="utf-8")
    assert "job_name: upcp-app" in cfg, "app scrape job"
    assert "- app:8080" in cfg, "target must be the compose service name"
    assert "environment: stage" in cfg, "stage label distinguishes series from test/dev"
    assert "job_name: upcp-otel" in cfg and "- otel-collector:8889" in cfg, (
        "collector self-metrics scrape"
    )
    assert "alerts.yml" in cfg, "rule files mount parity with the test stack"
    assert "upcp-security" not in cfg, (
        "stage runs no security suites — pushgateway job belongs to the test stack only"
    )


def _port_defaults(compose_text: str) -> dict[str, str]:
    """Extract {VAR: default} for every UPCP_PORT_* interpolation."""
    import re

    return dict(re.findall(r"UPCP_PORT_([A-Z_]+):-([0-9]+)", compose_text))


def test_stage_ports_do_not_collide_with_dev_test() -> None:
    """AC1/T4: ни один дефолтный порт stage не совпадает с dev/test."""
    stage = _port_defaults(_STAGE_COMPOSE.read_text(encoding="utf-8"))
    dev = _port_defaults((_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    test = _port_defaults((_ROOT / "docker-compose.test.yml").read_text(encoding="utf-8"))
    for env_name, other in (("dev", dev), ("test", test)):
        clash = sorted(set(stage.values()) & set(other.values()))
        assert not clash, f"stage ports clash with {env_name}: {clash}"


def test_requirements_include_otlp_exporter() -> None:
    """AC4: tracing.py импортирует otlp.grpc-экспортер — пакет обязан быть в requirements.

    В stage-образе пакета нет (ModuleNotFoundError: opentelemetry.exporter,
    проверено 2026-11-06) → console-fallback вместо трейсов.
    """
    reqs = (_ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    assert "opentelemetry-exporter-otlp-proto-grpc" in reqs, (
        "OTLP gRPC exporter required by app/shared/tracing.py (stage/dev envs)"
    )


# ────────────────────────────────────────────────────────────────────
# TASK-0181 — observability contour for the dev stack (root compose)
# ────────────────────────────────────────────────────────────────────

_DEV_COMPOSE = _ROOT / "docker-compose.yml"
_TEST_COMPOSE = _ROOT / "docker-compose.test.yml"
_DEV_PROM_CFG = _ROOT / "observability" / "prometheus-dev.yml"
_COLLECTOR_CFG = _ROOT / "observability" / "otel-collector-config.yaml"

# service → (image family, canonical port default for dev)
_DEV_OBSERVABILITY_SERVICES = {
    "prometheus": ("prom/prometheus", "UPCP_PORT_PROMETHEUS:-39090"),
    "grafana": ("grafana/grafana", "UPCP_PORT_GRAFANA:-33000"),
    "loki": ("grafana/loki", "UPCP_PORT_LOKI:-3100"),
    "tempo": ("grafana/tempo", "UPCP_PORT_TEMPO:-3200"),
    "otel-collector": ("otel/opentelemetry-collector-contrib", "UPCP_PORT_OTEL_GRPC:-4317"),
}


def test_dev_compose_observability_services_present() -> None:
    """AC1: 5 сервисов контура под профилем observability на dev-портах.

    Dev-порты (39090/33000/3100/3200/4317-4318) не пересекаются с test и
    stage — все три стека запускаются одновременно на одном хосте.
    """
    compose = _DEV_COMPOSE.read_text(encoding="utf-8")
    missing = []
    for service, (image, port_default) in _DEV_OBSERVABILITY_SERVICES.items():
        block = _compose_service_block(compose, service)
        if "observability" not in block:
            missing.append(f"{service}: no observability profile")
        if image not in block:
            missing.append(f"{service}: image {image} not found")
        if port_default not in block:
            missing.append(f"{service}: dev port default missing ({port_default})")
        if "127.0.0.1" not in block:
            missing.append(f"{service}: must bind 127.0.0.1 only")
        if service in ("prometheus", "grafana", "loki", "tempo") and (
            f"{service}-dev-data" not in block
        ):
            missing.append(f"{service}: dedicated *-dev-data volume missing")

    prometheus = _compose_service_block(compose, "prometheus")
    assert "./observability/prometheus-dev.yml" in prometheus, (
        "dev prometheus must use its own scrape config (environment: dev label)"
    )
    assert "./observability/alerts.yml" in prometheus, "alert rules parity with test/stage"

    grafana = _compose_service_block(compose, "grafana")
    assert "./observability/grafana/provisioning/datasources" in grafana, (
        "datasource provisioning mount"
    )
    assert "./observability/grafana/provisioning/dashboards/common.yaml" in grafana, (
        "dev/stage mount the shared dashboard provider only (TASK-0182)"
    )
    assert "./observability/grafana/dashboards/common" in grafana, "shared dashboards mount"
    assert "GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH" in grafana, (
        "home dashboard parity with test/stage"
    )
    assert not missing, missing


def test_dev_app_sets_otlp_endpoint() -> None:
    """AC4: dev-app шлёт трейсы в коллектор контура."""
    compose = _DEV_COMPOSE.read_text(encoding="utf-8")
    block = _compose_service_block(compose, "app")
    assert "OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4317" in block, (
        "dev app must export OTLP/gRPC to the collector service"
    )


def test_prometheus_dev_scrapes_app_with_dev_label() -> None:
    """AC3: dev-Prometheus скрейпит app /metrics с меткой environment=dev."""
    assert _DEV_PROM_CFG.is_file(), "observability/prometheus-dev.yml missing"
    cfg = _DEV_PROM_CFG.read_text(encoding="utf-8")
    assert "job_name: upcp-app" in cfg, "app scrape job"
    assert "- app:8080" in cfg, "target must be the compose service name"
    assert "environment: dev" in cfg, "dev label distinguishes series from test/stage"
    assert "job_name: upcp-otel" in cfg and "- otel-collector:8889" in cfg, (
        "collector self-metrics scrape"
    )
    assert "alerts.yml" in cfg, "rule files mount parity"
    assert "upcp-security" not in cfg, (
        "dev runs no security suites — pushgateway job belongs to the test stack only"
    )


def test_dev_ports_do_not_collide_with_test_stage() -> None:
    """AC1: ни один дефолтный порт dev не совпадает с test/stage."""
    dev = _port_defaults(_DEV_COMPOSE.read_text(encoding="utf-8"))
    test = _port_defaults(_TEST_COMPOSE.read_text(encoding="utf-8"))
    stage = _port_defaults(_STAGE_COMPOSE.read_text(encoding="utf-8"))
    for env_name, other in (("test", test), ("stage", stage)):
        clash = sorted(set(dev.values()) & set(other.values()))
        assert not clash, f"dev ports clash with {env_name}: {clash}"
    # sanity: the contour ports are actually declared by dev compose
    for var in ("LOKI", "TEMPO", "OTEL_GRPC", "OTEL_HTTP"):
        assert var in dev, f"UPCP_PORT_{var} missing from dev compose"


def test_collector_environment_label_is_env_driven() -> None:
    """AC6: общий конфиг коллектора не должен врать про окружение.

    До TASK-0181 const_labels/attributes были жёстко `test` → метрики dev и
    stage помечались чужим окружением. Коллектор раскрывает
    ``${env:VAR:-default}``; дефолт `test` сохраняет поведение тест-стека.
    """
    cfg = _COLLECTOR_CFG.read_text(encoding="utf-8")
    assert "${env:OTEL_DEPLOYMENT_ENVIRONMENT:-test}" in cfg, (
        "environment label must be env-driven with a test default"
    )
    assert "      environment: test" not in cfg, "hardcoded const_labels environment"
    assert "        value: test" not in cfg, "hardcoded deployment.environment attribute"

    dev = _compose_service_block(_DEV_COMPOSE.read_text(encoding="utf-8"), "otel-collector")
    assert "OTEL_DEPLOYMENT_ENVIRONMENT: dev" in dev, "dev collector label"
    stage = _compose_service_block(_STAGE_COMPOSE.read_text(encoding="utf-8"), "otel-collector")
    assert "OTEL_DEPLOYMENT_ENVIRONMENT: ${OTEL_DEPLOYMENT_ENVIRONMENT:-stage}" in stage, (
        "stage collector label (env-driven, stage default)"
    )


# ────────────────────────────────────────────────────────────────────
# TASK-0188 — observability contour for the deployed dev stack (upcp-dev)
# ────────────────────────────────────────────────────────────────────

_CI_FILE = _ROOT / ".gitlab-ci.yml"


def _ci_job_block(ci_text: str, job: str) -> str:
    """Return the YAML lines of one top-level CI job."""
    lines = ci_text.splitlines()
    start = next(
        (i for i, line in enumerate(lines) if line.strip() == f"{job}:"),
        None,
    )
    assert start is not None, f"CI job '{job}' not found"
    end = len(lines)
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if line and not line[0].isspace() and line.rstrip().endswith(":"):
            end = i
            break
    return "\n".join(lines[start:end])


def test_stage_prometheus_config_is_parameterized() -> None:
    """O1: the same compose file serves stage and dev — config is env-driven."""
    block = _compose_service_block(_STAGE_COMPOSE.read_text(encoding="utf-8"), "prometheus")
    assert "${UPCP_PROMETHEUS_CONFIG:-prometheus-stage.yml}" in block, (
        "deploy:dev must be able to mount prometheus-dev.yml without a second compose file"
    )


def test_deploy_dev_enables_the_observability_profile() -> None:
    """O3/O5: dev deploy starts the contour with its own ports and dev config."""
    block = _ci_job_block(_CI_FILE.read_text(encoding="utf-8"), "deploy:dev")
    assert "--profile observability" in block, (
        "without the profile upcp-dev exposes /metrics to nobody"
    )
    assert "UPCP_PROMETHEUS_CONFIG: prometheus-dev.yml" in block, (
        "dev series must be labeled environment=dev"
    )
    assert "OTEL_DEPLOYMENT_ENVIRONMENT: dev" in block, "collector label for dev"
    for var, port in (
        ("PROMETHEUS", "39096"),
        ("GRAFANA", "33003"),
        ("LOKI", "3103"),
        ("TEMPO", "3203"),
        ("OTEL_GRPC", "4323"),
        ("OTEL_HTTP", "4324"),
        ("ALERTMANAGER", "39097"),
    ):
        assert f'UPCP_PORT_{var}: "{port}"' in block, f"deploy:dev must set {var}={port}"


def test_deployed_dev_contour_ports_are_unique() -> None:
    """O4: the fourth contour must not collide with local/test/stage."""
    import re

    block = _ci_job_block(_CI_FILE.read_text(encoding="utf-8"), "deploy:dev")
    deployed = dict(re.findall(r'UPCP_PORT_([A-Z_]+): "([0-9]+)"', block))
    contour = {
        "PROMETHEUS",
        "GRAFANA",
        "LOKI",
        "TEMPO",
        "OTEL_GRPC",
        "OTEL_HTTP",
        "ALERTMANAGER",
    }
    assert contour <= set(deployed), f"missing contour ports: {sorted(contour - set(deployed))}"

    others = {
        "local": _port_defaults(_DEV_COMPOSE.read_text(encoding="utf-8")),
        "test": _port_defaults(_TEST_COMPOSE.read_text(encoding="utf-8")),
        "stage": _port_defaults(_STAGE_COMPOSE.read_text(encoding="utf-8")),
    }
    for env_name, ports in others.items():
        clash = sorted({deployed[v] for v in contour} & {ports[v] for v in contour if v in ports})
        assert not clash, f"deployed dev contour clashes with {env_name}: {clash}"


# ────────────────────────────────────────────────────────────────────
# TASK-0182 — alerts must fire and reach someone
# ────────────────────────────────────────────────────────────────────

_ALERTS = _ROOT / "observability" / "alerts.yml"
_ALERTMANAGER_CFG = _ROOT / "observability" / "alertmanager.yml"


def test_alert_rules_use_emitted_metric_names() -> None:
    """F1: the app exports ``upcp_http_*`` — unprefixed names never existed.

    Three rules (HighErrorRate/VeryHighErrorRate/HighLatencyP95) were
    permanently inactive because they queried ``http_requests_total``.
    """
    import re

    cfg = _ALERTS.read_text(encoding="utf-8")
    assert re.search(r"(?<!upcp_)http_requests_total", cfg) is None, (
        "alerts must use upcp_http_requests_total (the exported name)"
    )
    assert re.search(r"(?<!upcp_)http_request_duration_seconds", cfg) is None, (
        "alerts must use upcp_http_request_duration_seconds_bucket"
    )
    assert "upcp_http_requests_total" in cfg
    assert "upcp_http_request_duration_seconds_bucket" in cfg
    # exporter-backed rules stay, but only because the contour now runs the exporters
    for metric in ("pg_up", "pg_stat_activity_count", "redis_up"):
        assert metric in cfg, f"{metric} rule disappeared"


def test_prometheus_forwards_alerts_to_alertmanager() -> None:
    """F2: rules without an Alertmanager stay inside Prometheus."""
    for cfg_path, env_label in (
        (_DEV_PROM_CFG, "dev"),
        (_ROOT / "observability" / "prometheus-stage.yml", "stage"),
    ):
        cfg = cfg_path.read_text(encoding="utf-8")
        assert "alerting:" in cfg, f"{env_label}: no alerting block"
        assert "alertmanager:9093" in cfg, f"{env_label}: alertmanager target missing"

    assert _ALERTMANAGER_CFG.is_file(), "observability/alertmanager.yml missing"
    am = _ALERTMANAGER_CFG.read_text(encoding="utf-8")
    assert "route:" in am and "receivers:" in am, "alertmanager needs a route + receiver"
    assert "inhibit_rules:" in am, "AppDown must suppress dependent noise"


def test_compose_runs_alertmanager_and_exporters() -> None:
    """F2/F7: delivery + the exporters behind the DB/Redis alerts."""
    for compose_path, env_name in ((_DEV_COMPOSE, "dev"), (_STAGE_COMPOSE, "stage")):
        compose = compose_path.read_text(encoding="utf-8")

        am_block = _compose_service_block(compose, "alertmanager")
        assert "prom/alertmanager" in am_block
        assert "observability" in am_block
        assert "alertmanager.yml" in am_block
        assert "127.0.0.1" in am_block

        for exporter, image in (
            ("postgres-exporter", "prometheuscommunity/postgres-exporter"),
            ("redis-exporter", "oliver006/redis_exporter"),
        ):
            block = _compose_service_block(compose, exporter)
            assert image in block, f"{env_name}: {exporter} image missing"
            assert "observability" in block, f"{env_name}: {exporter} not in the profile"

        prom = (
            _DEV_PROM_CFG.read_text(encoding="utf-8")
            if env_name == "dev"
            else (_ROOT / "observability" / "prometheus-stage.yml").read_text(encoding="utf-8")
        )
        for job, target in (
            ("upcp-postgres", "- postgres-exporter:9187"),
            ("upcp-redis", "- redis-exporter:9121"),
        ):
            assert f"job_name: {job}" in prom, f"{env_name}: {job} scrape job missing"
            assert target in prom, f"{env_name}: {job} target missing"


# ────────────────────────────────────────────────────────────────────
# TASK-0182 — dashboard logic and per-environment scoping
# ────────────────────────────────────────────────────────────────────

_DASHBOARDS = _ROOT / "observability" / "grafana" / "dashboards"
_COMMON_DASHBOARDS = ("overview", "performance", "resources", "chaos")


def _dashboard(name: str) -> dict:
    import json

    return json.loads((_DASHBOARDS / "common" / f"{name}.json").read_text(encoding="utf-8"))


def _targets(data: dict) -> list[str]:
    return [t.get("expr", "") for p in data.get("panels", []) for t in p.get("targets", [])]


def test_error_rate_panels_read_zero_without_traffic() -> None:
    """F5: a bare ratio is empty (not 0) when no 5xx exist — panels said No data."""
    for name in ("overview", "performance", "chaos"):
        exprs = [e for e in _targets(_dashboard(name)) if 'status=~"5.."' in e]
        assert exprs, f"{name}: error-rate panel disappeared"
        for expr in exprs:
            assert "or vector(0)" in expr and "or vector(1)" in expr, (
                f"{name}: error-rate must fall back to 0 / 1 instead of an empty vector: {expr}"
            )


def test_dashboards_have_no_go_runtime_metrics() -> None:
    """F8: Go GC/goroutine panels in a Python app were permanently empty."""
    for name in _COMMON_DASHBOARDS:
        exprs = " ".join(_targets(_dashboard(name)))
        assert "go_gc_" not in exprs, f"{name}: Go GC metric in a Python app"
        assert "go_goroutines" not in exprs, f"{name}: Go goroutine metric in a Python app"


def test_dashboards_reference_datasource_variables() -> None:
    """Panels must not depend on Grafana's generated datasource hashes.

    Pinning custom uids in provisioning breaks existing installs ("data
    source not found"), so dashboards resolve datasources through their own
    ``${prometheus_ds}`` / ``${loki_ds}`` template variables instead.
    """
    for name in _COMMON_DASHBOARDS + ("security",):
        path = (
            _DASHBOARDS / "test" / "security.json"
            if name == "security"
            else _DASHBOARDS / "common" / f"{name}.json"
        )
        data = json.loads(path.read_text(encoding="utf-8"))
        variables = {v["name"] for v in data.get("templating", {}).get("list", [])}
        assert {"prometheus_ds", "loki_ds"} <= variables, f"{name}: datasource variables missing"
        for panel in data["panels"]:
            uid = panel.get("datasource", {}).get("uid", "")
            assert uid in ("${prometheus_ds}", "${loki_ds}"), (
                f"{name}/{panel['title']}: panel must use a datasource variable, got {uid!r}"
            )

    overview = _dashboard("overview")
    loki_panels = [
        p for p in overview["panels"] if p.get("datasource", {}).get("uid") == "${loki_ds}"
    ]
    assert loki_panels, "TASK-0182: no Loki logs panel — the logs pillar has no widget"
    assert any(p.get("type") == "logs" for p in loki_panels), "logs panel type"


def test_task_status_gauge_has_a_panel() -> None:
    """The newly emitted ``upcp_tasks_active`` must be visible somewhere."""
    exprs = " ".join(_targets(_dashboard("overview")))
    assert "upcp_tasks_active" in exprs


def test_security_dashboard_is_test_only() -> None:
    """F9: its source is the test-stack Pushgateway — dev/stage must not mount it."""
    assert (_DASHBOARDS / "test" / "security.json").is_file()
    assert not (_DASHBOARDS / "common" / "security.json").exists()
    dev_grafana = _compose_service_block(_DEV_COMPOSE.read_text(encoding="utf-8"), "grafana")
    stage_grafana = _compose_service_block(_STAGE_COMPOSE.read_text(encoding="utf-8"), "grafana")
    for env_name, block in (("dev", dev_grafana), ("stage", stage_grafana)):
        assert "dashboards/test" not in block, f"{env_name} mounts the test-only dashboard folder"
    test_grafana = _compose_service_block(_TEST_COMPOSE.read_text(encoding="utf-8"), "grafana")
    assert "./observability/grafana/dashboards" in test_grafana, "test stack mounts both folders"


def test_provisioning_does_not_pin_datasource_uids() -> None:
    """Provisioning must stay uid-agnostic so deployed volumes keep working."""
    cfg = (
        _ROOT
        / "observability"
        / "grafana"
        / "provisioning"
        / "datasources"
        / "test-datasources.yaml"
    ).read_text(encoding="utf-8")
    for pinned in ("uid: prometheus", "uid: loki"):
        assert pinned not in cfg, (
            f"{pinned} fails provisioning on an existing Grafana volume "
            "(datasource not found) — use dashboard datasource variables"
        )
