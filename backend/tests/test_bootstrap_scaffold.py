"""Bootstrap scaffold contracts — TASK-0156 ports + TASK-0192 drift gate.

The scaffolder's generated templates must emit the canonical
``UPCP_PORT_*`` prefix (the TASK-0119 contract), never the legacy
``UPCP_HTTP_PORT``-style names the root compose migrated away from.

TASK-0192 (SPEC-0030 AC9): the Design Gate / Batch merges drift gate —
generated copies of the live templates must be byte-identical to their
live sources, and the generated generics (AGENTS.md, docs/04, prompts/01)
must carry the Design Gate, Batch merges, preflight and P1–P17 markers.
"""

import sys
from pathlib import Path

import pytest

import bootstrap_upcp

REPO_ROOT = Path(__file__).resolve().parents[2]

LIVE_COPIED_SOURCES = (
    "docs/templates/SPEC-template.md",
    "docs/templates/DESIGN-template.md",
    "docs/templates/TASK-template.md",
    "docs/templates/BATCH-template.md",
    "docs/ops/merge-batches.md",
)

LEGACY_PORT_VARS = (
    "UPCP_HTTP_PORT",
    "UPCP_POSTGRES_PORT",
    "UPCP_PROMETHEUS_PORT",
    "UPCP_GRAFANA_PORT",
    "UPCP_FRONTEND_DEV_PORT",
)

CANONICAL_ENV_VARS = (
    "UPCP_PORT_BACKEND",
    "UPCP_PORT_POSTGRES",
    "UPCP_PORT_PROMETHEUS",
    "UPCP_PORT_GRAFANA",
    "UPCP_PORT_FRONTEND_DEV",
)

COMPOSE_CANONICAL_VARS = (
    "UPCP_PORT_BACKEND",
    "UPCP_PORT_PROMETHEUS",
    "UPCP_PORT_GRAFANA",
)


def _assert_no_legacy(text: str, where: str) -> None:
    for name in LEGACY_PORT_VARS:
        assert name not in text, f"legacy port var {name} still present in {where}"


def test_env_example_uses_canonical_port_vars() -> None:
    env = bootstrap_upcp.FILES[".env.example"]
    for name in CANONICAL_ENV_VARS:
        assert name in env, f"canonical {name} missing from .env.example"
    _assert_no_legacy(env, ".env.example")


def test_compose_uses_canonical_port_vars() -> None:
    compose = bootstrap_upcp.FILES["docker-compose.yml"]
    for name in COMPOSE_CANONICAL_VARS:
        assert name in compose, f"canonical {name} missing from docker-compose.yml"
    _assert_no_legacy(compose, "docker-compose.yml")


def test_generated_ports_doc_lists_canonical_vars() -> None:
    doc = bootstrap_upcp.FILES["docs/11-docker-and-ports.md"]
    for name in CANONICAL_ENV_VARS:
        assert f"`{name}`" in doc, f"canonical {name} missing from docs/11 table"
    _assert_no_legacy(doc, "docs/11-docker-and-ports.md")


# --- Design Gate / Batch merges drift gate (TASK-0192, SPEC-0030 AC9) ---


@pytest.fixture()
def generated_scaffold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run the real generator into an empty temp dir (smoke generation)."""
    monkeypatch.setattr(sys, "argv", ["bootstrap_upcp.py", str(tmp_path)])
    assert bootstrap_upcp.main() == 0, "bootstrap generation failed"
    return tmp_path


def test_live_source_copies_generated_byte_for_byte(
    generated_scaffold: Path,
) -> None:
    for rel in LIVE_COPIED_SOURCES:
        generated = generated_scaffold / rel
        assert generated.is_file(), f"{rel} missing from generated scaffold"
        assert generated.read_bytes() == (REPO_ROOT / rel).read_bytes(), (
            f"generated {rel} drifted from live source"
        )


def test_generated_agents_md_has_design_gate_and_batch_merges(
    generated_scaffold: Path,
) -> None:
    text = (generated_scaffold / "AGENTS.md").read_text(encoding="utf-8")
    assert "4.1 Design Gate" in text, "generated AGENTS.md lacks Design Gate section"
    assert "4.2 Batch merges" in text, "generated AGENTS.md lacks Batch merges section"


def test_generated_prompt01_stops_without_approved_design(
    generated_scaffold: Path,
) -> None:
    text = (generated_scaffold / "prompts/01-task-implementation-template.md").read_text(
        encoding="utf-8"
    )
    assert "not `APPROVED`" in text, "generated prompts/01 lacks approval preflight"
    assert "→ stop" in text, "generated prompts/01 lacks stop-without-approval rule"


def test_generated_spec_flow_carries_p1_p17_planning_markers(
    generated_scaffold: Path,
) -> None:
    spec_flow = (generated_scaffold / "docs/04-spec-flow.md").read_text(encoding="utf-8")
    assert "| P1 |" in spec_flow, "generated docs/04 lacks P1 planning marker"
    assert "| P17 |" in spec_flow, "generated docs/04 lacks P17 planning marker"
    agents = (generated_scaffold / "AGENTS.md").read_text(encoding="utf-8")
    assert "P1–P17" in agents, "generated AGENTS.md lacks P1–P17 planning criterion"
