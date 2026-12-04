"""T8 — order of states: a task cannot become `done` and `cancelled` at once.

Two write paths move the same row and decide independently whether the move is
allowed: ``POST /tasks/{id}/complete`` (the quality gate's "mark done") and
``PATCH /tasks/{id}`` with a lifecycle target. ``complete`` assigns the status
directly, while ``PATCH`` goes through the compare-and-set of SPEC-0041 — so
under READ COMMITTED both can answer 2xx and the last writer wins, telling one
caller that a transition happened that then disappeared.

The invariant is visible over HTTP: at most one of the two exclusive targets
may be accepted, and the row must read the accepted one. O7 judges that — it
needs no side table, only the intent each write carries and the read-back.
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

    async def cancel() -> Observation:
        await barrier.wait()
        # The board cancels through `/move` — the human graph allows
        # `in_progress → cancelled`, plain PATCH does not. 5 ms is the legal
        # schedule in which the compare-and-set of `move` commits first and
        # `complete`, which compares nothing, overwrites it afterwards; without
        # the head start the cheaper `complete` always wins and the class is
        # never provoked.
        await asyncio.sleep(0.005)
        sent = {"status": "cancelled"}
        response = await client.post(f"{path}/move", json=sent, headers=ctx.auth_headers())
        return Observation(
            "POST",
            f"{path}/move",
            response.status_code,
            connection="cancel",
            check="write",
            detail="" if response.status_code < 300 else response.text[:200],
            payload=json.dumps(sent),
        )

    observations = list(await asyncio.gather(complete(), cancel()))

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
