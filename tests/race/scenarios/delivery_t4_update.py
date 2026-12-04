"""T4 (update) — N projects renamed to one slug behind a barrier.

`create` was covered by `delivery_t4`; `update` runs the same
pre-check-then-write with only the unique index in between, so the losing PATCH
used to surface as a 500 (TASK-0290).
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
    tag = f"race-t4u-{ctx.seed}-{uuid.uuid4().hex[:8]}"
    workers = max(2, ctx.workers)
    project_ids: list[str] = []
    for index in range(workers):
        created = await client.post(
            "/api/v1/projects",
            json={"name": f"Race T4U {index} {tag}", "slug": f"{tag}-{index}"},
            headers=headers,
        )
        if created.status_code != 201:
            return [Observation("POST", "/api/v1/projects", created.status_code, connection="seed")]
        project_ids.append(created.json()["id"])

    target = f"{tag}-target"
    barrier = asyncio.Barrier(len(project_ids))

    async def attempt(index: int) -> Observation:
        await barrier.wait()
        response = await client.patch(
            f"/api/v1/projects/{project_ids[index]}", json={"slug": target}, headers=headers
        )
        return Observation(
            "PATCH", "/api/v1/projects/{id}", response.status_code, connection=f"c{index}"
        )

    return list(await asyncio.gather(*(attempt(i) for i in range(len(project_ids)))))
