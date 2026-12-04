"""T4 in the identity area: one agent name, N concurrent creates.

`agent.name` is unique and `create_agent` flushes without mapping the
violation, so the losers of this race surface as 500 instead of 409 — the
class TASK-0227/0290 fixed for slugs. O4 judges the status set: one winner,
the rest conflicts, never a server error.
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


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    workers = max(2, ctx.workers)
    name = f"race-dup-{ctx.seed}-{uuid.uuid4().hex[:8]}"
    barrier = asyncio.Barrier(workers)

    async def attempt(index: int) -> Observation:
        await barrier.wait()
        response = await client.post(
            AGENTS_PATH,
            json={"name": name, "description": "duplicate-name probe (TASK-0281)"},
            headers=ctx.auth_headers(),
        )
        return Observation(
            "POST",
            AGENTS_PATH,
            response.status_code,
            connection=f"dup{index}",
            detail="" if response.status_code < 300 else response.text[:200],
        )

    return list(await asyncio.gather(*(attempt(index) for index in range(workers))))
