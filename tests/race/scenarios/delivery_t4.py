"""T4 — one slug, N simultaneous creates behind a barrier: exactly one 201."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio
import uuid

import httpx

from race.contract import Observation, RunContext
from race.scenarios._auth import login


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    headers = await login(client, ctx)
    slug = f"race-t4-{ctx.seed}-{uuid.uuid4().hex[:8]}"
    workers = max(2, ctx.workers)
    barrier = asyncio.Barrier(workers)

    async def attempt(index: int) -> Observation:
        await barrier.wait()
        response = await client.post(
            "/api/v1/projects",
            json={"name": f"Race T4 {slug}", "slug": slug},
            headers=headers,
        )
        return Observation("POST", "/api/v1/projects", response.status_code, connection=f"c{index}")

    return list(await asyncio.gather(*(attempt(i) for i in range(workers))))
