"""DB connection-pool metrics sampler (TASK-0182).

``upcp_db_pool_connections{state}`` used to be declared but never written,
so the "DB Pool Connections" panels were permanently empty. The pool stats
are read from SQLAlchemy's pool — no database round-trip.
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.shared.database import engine
from app.shared.logging import get_logger
from app.shared.metrics import db_pool_connections

logger = get_logger(__name__)

DEFAULT_INTERVAL_SECONDS = 15.0


def refresh_db_pool_metrics(pool: Any) -> None:
    """Publish checked-out / checked-in / overflow pool sizes."""
    states = {
        "checked_out": pool.checkedout(),
        "checked_in": pool.checkedin(),
        "overflow": pool.overflow(),
    }
    for state, value in states.items():
        db_pool_connections.labels(state=state).set(value)


async def db_pool_metrics_loop(interval_seconds: float = DEFAULT_INTERVAL_SECONDS) -> None:
    """Refresh pool gauges forever; one failed tick never kills the loop."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            refresh_db_pool_metrics(engine.pool)
        except Exception as exc:  # pragma: no cover - defensive, logged
            logger.warning(f"db pool metrics refresh failed: {exc}")
