"""T2 — lost update: an accepted PATCH must survive a concurrent PATCH.

Four clients patch a *different* field of the same project behind a barrier and
one of them reads the row back. If a writer saves the whole row from a stale
snapshot, the other client's accepted change silently reverts — the classic
lost update. Patching the same field would be a legitimate last-writer-wins,
so the provocation needs distinct fields.

The current `PATCH` is a partial update (`exclude_unset` + `setattr`), so the
honest build is expected clean: this probe is regression protection against a
refactor to a full-row write, and O2 will be reused by T3/T15.
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio

import httpx

from race.contract import Observation, RunContext

PROJECTS = "/api/v1/projects"


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    tag = f"{ctx.seed}-{uuid.uuid4().hex[:8]}"
    project = await client.post(
        PROJECTS,
        json={"name": f"Race T2 {tag}", "slug": f"race-t2-{tag}"},
        headers=ctx.auth_headers(),
    )
    if project.status_code >= 300:
        return [
            Observation(
                "POST",
                PROJECTS,
                project.status_code,
                connection="setup",
                detail=project.text[:200],
            )
        ]

    path = f"{PROJECTS}/{project.json()['id']}"
    # One distinct field per writer: a shared field would be a legal
    # last-writer-wins and would hide the class under test.
    payloads = [
        {"name": f"Lost update {tag}"},
        {"slug": f"race-t2-{tag}-renamed"},
        {"description": f"lost update {tag}"},
        {"status": "archived"},
    ]
    workers = max(2, min(len(payloads), ctx.workers))
    barrier = asyncio.Barrier(workers)

    async def one(index: int) -> Observation:
        await barrier.wait()
        body = payloads[index]
        response = await client.patch(path, json=body, headers=ctx.auth_headers())
        return Observation(
            "PATCH",
            path,
            response.status_code,
            connection=f"w{index}",
            check="write",
            detail="" if response.status_code < 300 else response.text[:200],
            payload=json.dumps(body),
        )

    observations = list(await asyncio.gather(*(one(index) for index in range(workers))))

    readback = await client.get(path, headers=ctx.auth_headers())
    observations.append(
        Observation(
            "GET",
            path,
            readback.status_code,
            connection="readback",
            check="readback",
            detail="" if readback.status_code < 300 else readback.text[:200],
            payload=readback.text[:4000],
        )
    )
    return observations
