"""T4 (features) — one slug inside one project, N simultaneous creates.

Same provocation as ``delivery_t4`` but through the dependent resource: the
unique key is ``(project_id, slug)`` (migration 0011), and the pre-check is
just as blind to a concurrent insert (TASK-0227 AC3).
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
    tag = f"race-t4f-{ctx.seed}-{uuid.uuid4().hex[:8]}"
    project = await client.post(
        "/api/v1/projects", json={"name": f"Race T4F {tag}", "slug": tag}, headers=headers
    )
    if project.status_code != 201:
        return [Observation("POST", "/api/v1/projects", project.status_code, connection="seed")]

    path = f"/api/v1/projects/{project.json()['id']}/features"
    workers = max(2, ctx.workers)
    barrier = asyncio.Barrier(workers)
    body = {"name": f"Race T4F {tag}", "slug": tag}

    async def attempt(index: int) -> Observation:
        await barrier.wait()
        response = await client.post(path, json=body, headers=headers)
        return Observation("POST", path, response.status_code, connection=f"c{index}")

    return list(await asyncio.gather(*(attempt(i) for i in range(workers))))
