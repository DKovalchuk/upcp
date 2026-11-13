"""Contracts for perf metrics plumbing and the Perf Trends dashboard.

SPEC-0035 / TASK-0215 (pushgateway in dev + scrape) and TASK-0216
(dashboard emits only metrics the push body produces).

RED PHASE: dev compose has no pushgateway, `prometheus-dev.yml` has no scrape
job, the dashboard/provider do not exist — every test fails.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

COMPOSE_DEV = REPO_ROOT / "docker-compose.yml"
COMPOSE_TEST = REPO_ROOT / "docker-compose.test.yml"
COMPOSE_STAGE = REPO_ROOT / "docker-compose.stage.yml"
PROM_DEV = REPO_ROOT / "observability/prometheus-dev.yml"
DASHBOARD = REPO_ROOT / "observability/grafana/dashboards/dev/perf-trends.json"
PROVIDER = REPO_ROOT / "observability/grafana/provisioning/dashboards/dev.yaml"

PORT_RE = re.compile(r"\$\{UPCP_PORT_[A-Z_]+:-(\d+)\}")


def _ports(path: Path) -> list[str]:
    data = yaml.safe_load(path.read_text()) or {}
    ports: list[str] = []
    for service in (data.get("services") or {}).values():
        for mapping in service.get("ports") or []:
            ports.append(str(mapping))
    return ports


def test_dev_pushgateway_service_and_port():
    data = yaml.safe_load(COMPOSE_DEV.read_text())
    services = data.get("services") or {}
    assert "pushgateway" in services, "dev compose must define a pushgateway service"
    svc = services["pushgateway"]
    assert "observability" in (svc.get("profiles") or [])
    ports = [str(p) for p in svc.get("ports") or []]
    assert any("${UPCP_PORT_PUSHGATEWAY:-39098}" in p for p in ports), ports
    assert any(p.startswith("127.0.0.1:") for p in ports), "must bind to loopback"


def test_port_is_unique_across_contours():
    found: dict[str, int] = {}
    for path in (COMPOSE_DEV, COMPOSE_TEST, COMPOSE_STAGE):
        for mapping in _ports(path):
            for default in PORT_RE.findall(mapping):
                found[default] = found.get(default, 0) + 1
    assert found.get("39098") == 1, f"39098 must appear exactly once, got {found.get('39098')}"
    assert found.get("39092") == 1, "test pushgateway port must stay unique"


def test_prometheus_dev_scrapes_pushgateway():
    data = yaml.safe_load(PROM_DEV.read_text())
    jobs = {j.get("job_name"): j for j in data.get("scrape_configs") or []}
    assert "upcp-pushgateway" in jobs, sorted(jobs)
    job = jobs["upcp-pushgateway"]
    targets = [
        t for cfg in job.get("static_configs") or [] for t in cfg.get("targets") or []
    ]
    assert "pushgateway:9091" in targets
    assert job.get("honor_labels") is True


def test_dashboard_and_provider_exist():
    assert DASHBOARD.exists(), f"missing dashboard {DASHBOARD}"
    assert PROVIDER.exists(), f"missing provider {PROVIDER}"
    provider = yaml.safe_load(PROVIDER.read_text())
    paths = [p["options"]["path"] for p in provider["providers"]]
    assert "/etc/grafana/dashboards/dev" in paths
    compose = yaml.safe_load(COMPOSE_DEV.read_text())
    volumes = compose["services"]["grafana"]["volumes"]
    assert any("provisioning/dashboards/dev.yaml" in v for v in volumes)
    assert any("dashboards/dev" in v for v in volumes)


def test_dashboard_uses_datasource_variable_not_pinned_uid():
    text = DASHBOARD.read_text()
    assert "${datasource}" in text, "panels must use the datasource variable"
    raw = json.loads(text)
    assert raw.get("uid") == "upcp-perf-trends"


def test_dashboard_metrics_are_emitted():
    from tests.performance import verdict as V

    sample = {
        "schema": "upcp-perf-verdict/v1",
        "generated_at": "2026-11-13T08:00:00Z",
        "profile": "verdict",
        "verdict": "neutral",
        "reference": {"kind": "rolling_median", "samples": 1},
        "meta": {"commit_sha": "deadbeef", "pipeline_id": 510},
        "aggregate": {"p95_ms": 100.0, "p99_ms": 120.0, "rps": 10.0,
                      "error_rate_pct": 0.0, "slo_pass_ratio": 1.0},
        "deltas": [],
        "thresholds": {},
        "history": {"available": True, "entries_used": 1},
        "gate_policy": "advisory",
    }
    body = V.build_push_body(sample)
    emitted = set(re.findall(r"upcp_perf_[a-z_]+", body))
    used = set(re.findall(r"upcp_perf_[a-z_]+", DASHBOARD.read_text()))
    assert used, "dashboard references no perf metrics"
    missing = used - emitted
    assert not missing, f"dashboard references unemitted metrics: {sorted(missing)}"


def test_dashboard_queries_are_zero_safe():
    text = DASHBOARD.read_text()
    assert "or vector(0)" in text, "panels must render 0 instead of 'No data'"
