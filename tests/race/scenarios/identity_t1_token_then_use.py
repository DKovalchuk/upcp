"""T1 in the identity area: a fresh token must work on the very next request.

TASK-0143: the auth path reads the token row in a different session, so
issuing a key had to commit before responding. If it does not, the client
gets 401 with a key it was just told is valid. Eight chains start together,
each create → token → use, so a token request can land while other requests'
teardowns are still pending; O1 judges the representative pair (first chain
whose use failed, otherwise the first). The raw key never leaves the header.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio

import httpx

from race.contract import Observation, RunContext
from race.scenarios._agents import AGENTS_PATH, agent_headers

ME = "/api/v1/agent/me"
TOKEN_NAME = "race-identity-use"


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    workers = max(2, ctx.workers)
    barrier = asyncio.Barrier(workers)

    async def one(index: int) -> tuple[Observation, Observation | None]:
        await barrier.wait()
        name = f"race-id-{ctx.seed}-{uuid.uuid4().hex[:8]}-{index}"
        create = await client.post(
            AGENTS_PATH,
            json={"name": name, "description": "identity probe (TASK-0280)"},
            headers=ctx.auth_headers(),
        )
        if create.status_code >= 300:
            return (
                Observation(
                    "POST",
                    AGENTS_PATH,
                    create.status_code,
                    connection=f"identity{index}",
                    detail=create.text[:200],
                ),
                None,
            )

        tokens_path = f"{AGENTS_PATH}/{create.json()['id']}/tokens"
        issued = await client.post(
            tokens_path,
            json={"name": TOKEN_NAME, "scopes": ["agent:self"]},
            headers=ctx.auth_headers(),
        )
        token_obs = Observation(
            "POST",
            tokens_path,
            issued.status_code,
            connection=f"identity{index}",
            detail="" if issued.status_code < 300 else issued.text[:200],
        )
        if issued.status_code >= 300:
            return token_obs, None
        me = await client.get(ME, headers=agent_headers(issued.json()["token"]))
        return token_obs, Observation(
            "GET",
            ME,
            me.status_code,
            connection=f"identity{index}",
            detail="" if me.status_code < 300 else me.text[:200],
        )

    pairs = await asyncio.gather(*(one(index) for index in range(workers)))

    for first, dependent in pairs:
        if dependent is not None and not dependent.ok_status:
            return [first, dependent]
    complete = [(first, dependent) for first, dependent in pairs if dependent]
    if complete:
        return [complete[0][0], complete[0][1]]
    return [first for first, _ in pairs[:1]]
