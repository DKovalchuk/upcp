"""T6 — N distinct claimants, one ready task: exactly one claim wins (O5).

Structure per repeat (TASK-0220 D1/D2):

1. mint N agents with N keys;
2. seed a project/feature with two ready tasks;
3. *control claim* on task A by the first agent — a probe that cannot
   authenticate must report `env`, not "the product let two in";
4. barrier, then N agents claim task B with their own keys.

The losers' contract is 409 (D3): 403/404 in the race are unexpected
statuses, because a broken authorization would otherwise look like a
conflict. The control claim is the only place where 4xx is expected.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio

import httpx

from race.contract import Observation, RunContext
from race.scenarios._agents import agent_headers, provision_agents

CLAIM = "/api/v1/tasks/{task_id}/claim"


def control_failure(first: Observation, retry: Observation | None) -> list[Observation] | None:
    """Observations to judge when the control claim did not answer 201.

    `None` means the control claim succeeded and the barrier may run. A 4xx
    control claim yields a single observation, which O5 reports as `env`
    (the probe could not authenticate). A 5xx is a product finding, so a
    second, real observation is returned: O5 then sees a server error
    instead of hiding it behind the two-observation environment minimum.
    """
    if first.ok_status:
        return None
    if first.status >= 500:
        return [first] if retry is None else [first, retry]
    return [first]


async def _seed_ready_tasks(client: httpx.AsyncClient, ctx: RunContext, count: int) -> list[str]:
    """Create a project → feature → ``count`` tasks already in ``ready``."""
    headers = ctx.auth_headers()
    slug = f"race-t6-{ctx.seed}-{uuid.uuid4().hex[:8]}"
    project = await client.post(
        "/api/v1/projects", json={"name": f"Race T6 {slug}", "slug": slug}, headers=headers
    )
    project.raise_for_status()
    project_id = project.json()["id"]

    feature = await client.post(
        f"/api/v1/projects/{project_id}/features",
        json={"name": f"Race T6 feature {slug}", "slug": f"feature-{slug}"},
        headers=headers,
    )
    feature.raise_for_status()
    feature_id = feature.json()["id"]

    task_ids: list[str] = []
    for index in range(count):
        task = await client.post(
            f"/api/v1/features/{feature_id}/tasks",
            json={"title": f"Race T6 claim {slug} #{index}", "status": "ready"},
            headers=headers,
        )
        task.raise_for_status()
        task_ids.append(str(task.json()["id"]))
    return task_ids


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    workers = max(2, ctx.workers)
    tokens = await provision_agents(client, ctx, workers)
    control_task, race_task = await _seed_ready_tasks(client, ctx, 2)
    claim_path = CLAIM.format(task_id=control_task)

    control = await client.post(claim_path, json={}, headers=agent_headers(tokens[0]))
    first = Observation("POST", claim_path, control.status_code, connection="control")
    if not first.ok_status:
        retry = await client.post(claim_path, json={}, headers=agent_headers(tokens[0]))
        second = Observation("POST", claim_path, retry.status_code, connection="control-retry")
        return control_failure(first, second) or []

    race_path = CLAIM.format(task_id=race_task)
    barrier = asyncio.Barrier(workers)

    async def attempt(index: int) -> Observation:
        await barrier.wait()
        response = await client.post(race_path, json={}, headers=agent_headers(tokens[index]))
        return Observation("POST", race_path, response.status_code, connection=f"agent{index}")

    return list(await asyncio.gather(*(attempt(i) for i in range(workers))))
