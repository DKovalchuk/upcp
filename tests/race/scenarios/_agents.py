"""Claimants for the T6 probe: N distinct agents, one key each (TASK-0220 D1).

The claim contract asks "who owns the task", so a race is only meaningful
between *different* pretenders: N requests under one key would prove session
reuse, not ownership. Both artifacts are minted through the web surface with
the run's superuser JWT — `POST /agents` then `POST /agents/{id}/tokens`
(TASK-0068, SPEC-0028 AC6: keys are fail-closed scoped at issuance).
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import httpx  # noqa: E402

from race.contract import RunContext  # noqa: E402

AGENTS_PATH = "/api/v1/agents"
AGENT_SCOPE = "agent:workflow"
# The AGENT write surface is X-Agent-Token (SPEC-0028 S28.3), not Bearer:
# a Bearer key answers 401 "Missing agent token" (measured 2026-12-02).
AGENT_HEADER = "X-Agent-Token"


def agent_headers(token: str) -> dict[str, str]:
    """Headers for an agent-surface call (claim/release/heartbeat)."""
    return {AGENT_HEADER: token}


async def provision_agent(client: httpx.AsyncClient, ctx: RunContext, index: int) -> str:
    """Create one agent and return the raw token of its workflow-scoped key."""
    name = f"race-t6-{ctx.seed}-{uuid.uuid4().hex[:8]}-{index}"
    created = await client.post(
        AGENTS_PATH,
        json={"name": name, "description": "race contour claimant (TASK-0220)"},
        headers=ctx.auth_headers(),
    )
    created.raise_for_status()
    agent_id = str(created.json()["id"])

    issued = await client.post(
        f"{AGENTS_PATH}/{agent_id}/tokens",
        json={"name": f"{name}-claim", "scopes": [AGENT_SCOPE]},
        headers=ctx.auth_headers(),
    )
    issued.raise_for_status()
    return str(issued.json()["token"])


async def provision_agents(client: httpx.AsyncClient, ctx: RunContext, count: int) -> list[str]:
    """One agent per claimant; creation is sequential (N is small, 8 by default)."""
    return [await provision_agent(client, ctx, index) for index in range(count)]
