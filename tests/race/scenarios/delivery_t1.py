"""T1 — a 201 must be visible to the very next request (TASK-0210 class)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import uuid

import httpx

from race.contract import Observation, RunContext
from race.scenarios._auth import login


async def run(client: httpx.AsyncClient, ctx: RunContext) -> list[Observation]:
    headers = await login(client, ctx)
    slug = f"race-t1-{ctx.seed}-{uuid.uuid4().hex[:8]}"

    created = await client.post(
        "/api/v1/projects", json={"name": f"Race T1 {slug}", "slug": slug}, headers=headers
    )
    create_obs = Observation("POST", "/api/v1/projects", created.status_code, connection="A")
    if not create_obs.ok_status:
        return [create_obs]

    project_id = created.json()["id"]
    dependent = await client.post(
        f"/api/v1/projects/{project_id}/features",
        json={"name": f"Race feature {slug}", "slug": f"feature-{slug}"},
        headers=headers,
    )
    return [
        create_obs,
        Observation(
            "POST",
            f"/api/v1/projects/{project_id}/features",
            dependent.status_code,
            connection="B",
        ),
    ]
