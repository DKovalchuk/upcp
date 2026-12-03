"""T5 — double submit: one component, even when the same payload is retried.

UPCP has no Idempotency-Key, so the observable contract of "one effect, one
object" is the unique key the server derives itself: the component slug comes
from the name. Eight clients submit the *same* payload without a slug behind a
barrier, then the payload is retried once more, as a client would after a
timeout. One 201 and the rest 409 means the double submit was absorbed; a
second 201 means the effect duplicated, a 500 means the unique index leaked.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio

import httpx

from race.contract import Observation, RunContext


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    project_slug = f"race-t5-{ctx.seed}-{uuid.uuid4().hex[:8]}"
    project = await client.post(
        "/api/v1/projects",
        json={"name": f"Race T5 {project_slug}", "slug": project_slug},
        headers=ctx.auth_headers(),
    )
    if project.status_code >= 300:
        return [
            Observation(
                "POST",
                "/api/v1/projects",
                project.status_code,
                connection="setup",
                detail=project.text[:200],
            )
        ]

    path = f"/api/v1/projects/{project.json()['id']}/components"
    # No slug on purpose: the server derives it from the name, so a retry of
    # the identical payload must land on the same unique key.
    payload = {"name": f"race dup {uuid.uuid4().hex[:8]} component"}
    workers = max(2, ctx.workers)
    barrier = asyncio.Barrier(workers)

    async def attempt(index: int) -> Observation:
        await barrier.wait()
        response = await client.post(path, json=payload, headers=ctx.auth_headers())
        return Observation(
            "POST",
            path,
            response.status_code,
            connection=f"dup{index}",
            detail="" if response.status_code < 300 else response.text[:200],
        )

    observations = list(await asyncio.gather(*(attempt(index) for index in range(workers))))

    retry = await client.post(path, json=payload, headers=ctx.auth_headers())
    observations.append(
        Observation(
            "POST",
            path,
            retry.status_code,
            connection="retry",
            detail="" if retry.status_code < 300 else retry.text[:200],
        )
    )
    return observations
