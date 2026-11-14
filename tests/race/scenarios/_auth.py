"""Shared auth helper for race scenarios (black-box: HTTP only)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import httpx  # noqa: E402

from race.contract import RunContext  # noqa: E402

HEADERS = {"Content-Type": "application/json"}


async def login(client: httpx.AsyncClient, ctx: RunContext) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": ctx.email, "password": ctx.password},
        headers=HEADERS,
    )
    response.raise_for_status()
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}", **HEADERS}
