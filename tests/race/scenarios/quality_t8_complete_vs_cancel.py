"""T8 — order of states: a task cannot become `done` and `cancelled` at once.

Two write paths move the same row out of ``in_progress``: ``POST
/tasks/{id}/complete`` (the quality gate's "mark done") and ``PATCH
/tasks/{id}`` with ``needs_clarification``. ``complete`` used to assign the
status directly — no transition check, no compare-and-set — while ``PATCH``
did both, so both could answer 2xx and the loser's transition vanished after
being acknowledged.

The invariant is visible over HTTP: at most one of the two exclusive targets
may be accepted, and the row must read the accepted one. Neither target is
reachable from the other in the strict graph, so two 2xx is never a legal
sequence. O7 judges that; it needs no side table.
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
        json={"name": f"Race T8 {tag}", "slug": f"race-t8-{tag}"},
        headers=ctx.auth_headers(),
    )
    if project.status_code >= 300:
        return [_failed("POST", "/api/v1/projects", project, "setup")]

    feature = await client.post(
        f"/api/v1/projects/{project.json()['id']}/features",
        json={"name": f"Race T8 feature {tag}", "slug": f"race-t8-{tag}-f"},
        headers=ctx.auth_headers(),
    )
    if feature.status_code >= 300:
        return [_failed("POST", "/api/v1/features", feature, "setup")]

    task = await client.post(
        f"/api/v1/features/{feature.json()['id']}/tasks",
        json={"title": f"Race T8 {tag}", "status": "in_progress"},
        headers=ctx.auth_headers(),
    )
    if task.status_code >= 300:
        return [_failed("POST", "/api/v1/tasks", task, "setup")]

    task_id = str(task.json()["id"])
    path = f"{TASKS}/{task_id}"
    barrier = asyncio.Barrier(2)

    async def complete() -> Observation:
        await barrier.wait()
        response = await client.post(f"{path}/complete", headers=ctx.auth_headers())
        return Observation(
            "POST",
            f"{path}/complete",
            response.status_code,
            connection="complete",
            check="write",
            detail="" if response.status_code < 300 else response.text[:200],
            payload=json.dumps({"status": "done"}),
        )

    async def park() -> Observation:
        await barrier.wait()
        # `needs_clarification` is the strict-graph edge out of `in_progress`
        # that is not `done`: PATCH validates and compares, exactly like
        # `complete` now does. Neither target is reachable from the other, so
        # two 2xx cannot be a legal sequence — unlike `/move`, which can walk
        # back from `done` to `cancelled` and would make the probe ambiguous.
        sent = {"status": "needs_clarification"}
        response = await client.patch(path, json=sent, headers=ctx.auth_headers())
        return Observation(
            "PATCH",
            path,
            response.status_code,
            connection="park",
            check="write",
            detail="" if response.status_code < 300 else response.text[:200],
            payload=json.dumps(sent),
        )

    observations = list(await asyncio.gather(complete(), park()))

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
    return observations
