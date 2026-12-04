"""T3 — write skew: a task cannot be claimed and cancelled at the same time.

A task in `ready` allows both moves: an agent may claim it and a human may
cancel it. Each path reads `task.status`, validates it and then writes the
status *unconditionally* — the unique index only guards the claim row. Under
READ COMMITTED both readers can see `ready`, so both can commit: the task ends
up `cancelled` with a live claim, or an acknowledged cancel is silently
overwritten by the claim.

The invariant is visible over HTTP: an active claim means `claimed`. The probe
therefore reads both the task and its claims back, and O3 judges the pair.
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
from race.scenarios._agents import agent_headers, provision_agent

TASKS = "/api/v1/tasks"


def _failed(method: str, path: str, response: httpx.Response, connection: str) -> Observation:
    return Observation(
        method,
        path,
        response.status_code,
        connection=connection,
        detail=response.text[:200],
    )


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    tag = f"{ctx.seed}-{uuid.uuid4().hex[:8]}"
    project = await client.post(
        "/api/v1/projects",
        json={"name": f"Race T3 {tag}", "slug": f"race-t3-{tag}"},
        headers=ctx.auth_headers(),
    )
    if project.status_code >= 300:
        return [_failed("POST", "/api/v1/projects", project, "setup")]

    feature = await client.post(
        f"/api/v1/projects/{project.json()['id']}/features",
        json={"name": f"Race T3 feature {tag}", "slug": f"race-t3-{tag}-f"},
        headers=ctx.auth_headers(),
    )
    if feature.status_code >= 300:
        return [_failed("POST", "/api/v1/features", feature, "setup")]

    task = await client.post(
        f"/api/v1/features/{feature.json()['id']}/tasks",
        json={"title": f"Race T3 {tag}", "status": "ready"},
        headers=ctx.auth_headers(),
    )
    if task.status_code >= 300:
        return [_failed("POST", "/api/v1/tasks", task, "setup")]

    task_id = str(task.json()["id"])
    path = f"{TASKS}/{task_id}"
    # The claim half speaks the agent surface (X-Agent-Token), the cancel half
    # the human one (Bearer); both are legal from `ready`.
    token = await provision_agent(client, ctx, 0)
    barrier = asyncio.Barrier(2)

    async def claim() -> Observation:
        await barrier.wait()
        response = await client.post(f"{path}/claim", json={}, headers=agent_headers(token))
        return Observation(
            "POST",
            f"{path}/claim",
            response.status_code,
            connection="claim",
            check="write",
            detail="" if response.status_code < 300 else response.text[:200],
            payload=json.dumps({"claim": True}),
        )

    async def cancel() -> Observation:
        await barrier.wait()
        sent = {"status": "cancelled"}
        response = await client.patch(path, json=sent, headers=ctx.auth_headers())
        return Observation(
            "PATCH",
            path,
            response.status_code,
            connection="cancel",
            check="write",
            detail="" if response.status_code < 300 else response.text[:200],
            payload=json.dumps(sent),
        )

    observations = list(await asyncio.gather(claim(), cancel()))

    state = await client.get(path, headers=ctx.auth_headers())
    observations.append(
        Observation(
            "GET",
            path,
            state.status_code,
            connection="readback",
            check="readback",
            detail="" if state.status_code < 300 else state.text[:200],
            payload=state.text[:4000],
        )
    )
    claims = await client.get(f"{path}/claims", headers=ctx.auth_headers())
    observations.append(
        Observation(
            "GET",
            f"{path}/claims",
            claims.status_code,
            connection="readback",
            check="readback",
            detail="" if claims.status_code < 300 else claims.text[:200],
            payload=claims.text[:8000],
        )
    )
    return observations
