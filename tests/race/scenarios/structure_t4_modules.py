"""T4 (modules) — one slug inside one component, N simultaneous creates.

The structure context had no probe at all. The unique key is
``(component_id, slug)`` (migration 0011) and the service pre-checks with a
``SELECT`` just like features do, so a concurrent insert can slip past the
check and reach the database constraint: the contract is one 201 and the rest
409, never a 500.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio
import uuid

import httpx

from race.contract import Observation, RunContext


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    headers = ctx.auth_headers()
    tag = f"race-t4m-{ctx.seed}-{uuid.uuid4().hex[:8]}"
    project = await client.post(
        "/api/v1/projects", json={"name": f"Race T4M {tag}", "slug": f"{tag}-p"}, headers=headers
    )
    if project.status_code != 201:
        return [Observation("POST", "/api/v1/projects", project.status_code, connection="seed")]

    component = await client.post(
        f"/api/v1/projects/{project.json()['id']}/components",
        json={"name": f"Race T4M {tag}", "slug": f"{tag}-c"},
        headers=headers,
    )
    if component.status_code != 201:
        return [
            Observation("POST", "/api/v1/components", component.status_code, connection="seed")
        ]

    path = f"/api/v1/components/{component.json()['id']}/modules"
    workers = max(2, ctx.workers)
    barrier = asyncio.Barrier(workers)
    body = {"name": f"Race T4M {tag}", "slug": f"{tag}-m"}

    async def attempt(index: int) -> Observation:
        await barrier.wait()
        response = await client.post(path, json=body, headers=headers)
        return Observation("POST", path, response.status_code, connection=f"c{index}")

    return list(await asyncio.gather(*(attempt(i) for i in range(workers))))
