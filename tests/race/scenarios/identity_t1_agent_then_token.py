"""T1 in the identity area: an agent created now must accept a token now.

Gate 3296 lost exactly this chain: create answered 2xx, the token request
looked up an agent that had not been committed, and the client got 404. The
window is between the response and the teardown commit, so one sequential
chain almost never sees it (measured 2026-12-02: a mutant without the commit
stayed clean 0/5). Eight chains behind a barrier keep that window open.

O1 still judges two observations: the scenario reports the representative
pair — the first chain whose dependent request failed, otherwise the first
one. The raw key is never logged.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio

import httpx

from race.contract import Observation, RunContext
from race.scenarios._agents import AGENTS_PATH

TOKEN_NAME = "race-identity-key"


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    workers = max(2, ctx.workers)
    barrier = asyncio.Barrier(workers)

    async def one(index: int) -> tuple[Observation, Observation | None]:
        # Start together, then each chain runs create → token back-to-back:
        # the token request races its own teardown commit while seven other
        # requests keep the server busy (the shape gate 3296 had).
        await barrier.wait()
        name = f"race-id-{ctx.seed}-{uuid.uuid4().hex[:8]}-{index}"
        create = await client.post(
            AGENTS_PATH,
            json={"name": name, "description": "identity probe (TASK-0280)"},
            headers=ctx.auth_headers(),
        )
        create_obs = Observation(
            "POST",
            AGENTS_PATH,
            create.status_code,
            connection=f"identity{index}",
            detail="" if create.status_code < 300 else create.text[:200],
        )
        if create.status_code >= 300:
            return create_obs, None
        tokens_path = f"{AGENTS_PATH}/{create.json()['id']}/tokens"
        issued = await client.post(
            tokens_path,
            json={"name": TOKEN_NAME, "scopes": ["agent:self"]},
            headers=ctx.auth_headers(),
        )
        return create_obs, Observation(
            "POST",
            tokens_path,
            issued.status_code,
            connection=f"identity{index}",
            detail="" if issued.status_code < 300 else issued.text[:200],
        )

    pairs = await asyncio.gather(*(one(index) for index in range(workers)))

    for create_obs, dependent in pairs:
        if dependent is not None and not dependent.ok_status:
            return [create_obs, dependent]
    created = [(create_obs, dependent) for create_obs, dependent in pairs if dependent]
    if created:
        return [created[0][0], created[0][1]]
    return [create_obs for create_obs, _ in pairs[:1]]
