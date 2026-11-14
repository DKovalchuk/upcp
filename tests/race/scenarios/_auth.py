"""Single sign-in for race scenarios (black-box: HTTP only)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import httpx  # noqa: E402

from race.contract import RunContext  # noqa: E402

HEADERS = {"Content-Type": "application/json"}


async def authenticate(client: httpx.AsyncClient, ctx: RunContext) -> None:
    """Sign in ONCE per run.

    Per-repeat logins tripped the login rate limit (429) on 2026-11-14, which
    the oracle then reported as `env` — the contour must not spend its
    credential budget on repeats.
    """
    response = await client.post(
        "/auth/login",
        json={"email": ctx.email, "password": ctx.password},
        headers=HEADERS,
    )
    response.raise_for_status()
    ctx.token = str(response.json()["access_token"])
