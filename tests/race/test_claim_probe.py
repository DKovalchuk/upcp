"""Contract of the T6 claim probe (SPEC-0036 D4, TASK-0220).

The probe needs N *different* claimants (D1: one owner is a property of
different pretenders, not of N requests under one key) and a control claim
(D2): when the probe itself cannot authenticate, the run is `env`, never
"the product let two in". A control claim that answers 5xx is a finding, so
it must reach the oracle as two observations rather than a single `env` one.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import yaml

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from race.contract import Observation, RunContext  # noqa: E402
from race.scenarios import _agents, delivery_t6  # noqa: E402

RACE_DIR = Path(__file__).resolve().parent


def _ctx() -> RunContext:
    ctx = RunContext(base_url="http://localhost:1", email="a@b.c", password="x", seed=7, workers=3)
    ctx.token = "jwt-from-run"
    return ctx


def test_provision_agents_mints_one_token_per_distinct_agent() -> None:
    seen: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer jwt-from-run"
        if request.url.path == _agents.AGENTS_PATH:
            seen.append(("create", {}))
            return httpx.Response(201, json={"id": f"agent-{len(seen)}"})
        assert request.url.path.endswith("/tokens")
        payload = json.loads(request.content)
        seen.append(("token", payload))
        return httpx.Response(201, json={"token": f"tok-{len(seen)}"})

    async def collect() -> list[str]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(base_url="http://localhost:1", transport=transport) as client:
            return await _agents.provision_agents(client, _ctx(), 3)

    # Sync on purpose: the contour's unit tests run in the gate job, which
    # installs pytest but not pytest-asyncio (tests/security/requirements.txt).
    tokens = asyncio.run(collect())

    assert len(set(tokens)) == 3, "every claimant needs its own key (D1)"
    assert [kind for kind, _ in seen] == ["create", "token"] * 3
    for kind, payload in seen:
        if kind == "token":
            assert payload["scopes"] == ["agent:workflow"], (
                "the key must be fail-closed scoped to the workflow surface"
            )


def test_a_control_claim_that_fails_to_authenticate_is_env() -> None:
    first = Observation("POST", "/api/v1/tasks/t/claim", 403)
    retry = Observation("POST", "/api/v1/tasks/t/claim", 403)
    observations = delivery_t6.control_failure(first, retry)
    assert observations == [first], "a 4xx control claim may only produce `env`"


def test_a_control_claim_server_error_reaches_the_oracle() -> None:
    """A 500 on a plain claim is a product finding, not environment noise (D2)."""
    first = Observation("POST", "/api/v1/tasks/t/claim", 500)
    retry = Observation("POST", "/api/v1/tasks/t/claim", 500)
    observations = delivery_t6.control_failure(first, retry)
    assert observations == [first, retry], "two observations let O5 call the 5xx red"


def test_a_successful_control_claim_lets_the_barrier_run() -> None:
    ok = Observation("POST", "/api/v1/tasks/t/claim", 201)
    assert delivery_t6.control_failure(ok, None) is None


def test_agent_calls_use_the_agent_surface_header() -> None:
    """`Authorization: Bearer <agent key>` answers 401 'Missing agent token'.

    Measured on the stand 2026-12-02: the AGENT write surface reads
    `X-Agent-Token` (SPEC-0028 S28.3) — the probe must not guess otherwise.
    """
    assert _agents.agent_headers("tok") == {"X-Agent-Token": "tok"}
    source = (RACE_DIR / "scenarios" / "delivery_t6.py").read_text(encoding="utf-8")
    assert "agent_headers(" in source
    assert "Bearer" not in source.split("async def run", 1)[1]


def test_the_t6_hypothesis_is_enabled_and_has_a_scenario() -> None:
    raw = yaml.safe_load((RACE_DIR / "hypotheses" / "delivery.yaml").read_text(encoding="utf-8"))
    t6 = [h for h in raw["hypotheses"] if h["class"] == "T6"]
    assert t6, "T6 is not declared"
    assert t6[0].get("enabled", True) is True, "the claim probe stays dead until TASK-0220 lands"
    assert t6[0]["oracle"] == "O5"
    assert (RACE_DIR / "scenarios" / f"{t6[0]['scenario']}.py").is_file()
