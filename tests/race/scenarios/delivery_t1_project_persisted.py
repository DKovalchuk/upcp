"""T1b — a 2xx create must be readable on the next request (TASK-0298).

The class that bit the contour itself: `claim` answered 2xx to eight agents
and persisted nothing (TASK-0293). Codes alone look healthy — only a
read-back by id shows the write is gone. Unique slugs on purpose: a non-2xx
create here cannot be a legitimate conflict, so O6 may call it a violation.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio

import httpx

from race.contract import Observation, RunContext

PROJECTS = "/api/v1/projects"


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    workers = max(2, ctx.workers)
    barrier = asyncio.Barrier(workers)

    async def one(index: int) -> list[Observation]:
        await barrier.wait()
        slug = f"race-persist-{ctx.seed}-{uuid.uuid4().hex[:8]}-{index}"
        write = await client.post(
            PROJECTS,
            json={"name": f"Persist {slug}", "slug": slug},
            headers=ctx.auth_headers(),
        )
        observations = [
            Observation("POST", PROJECTS, write.status_code, connection=f"w{index}", check="write")
        ]
        try:
            project_id = write.json().get("id")
        except ValueError:
            project_id = None
        if write.status_code < 300 and project_id:
            read = await client.get(f"{PROJECTS}/{project_id}", headers=ctx.auth_headers())
            observations.append(
                Observation(
                    "GET",
                    f"{PROJECTS}/{project_id}",
                    read.status_code,
                    connection=f"w{index}",
                    check="readback",
                    detail="" if read.status_code < 300 else read.text[:200],
                )
            )
        return observations

    groups = await asyncio.gather(*(one(index) for index in range(workers)))
    return [observation for group in groups for observation in group]
