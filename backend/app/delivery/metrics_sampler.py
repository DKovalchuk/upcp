"""Task-status metrics sampler (TASK-0182).

``upcp_tasks_active{status}`` was declared but never written. A periodic
aggregate read keeps the gauge in sync with the database without touching
the delivery write paths (a per-transition increment would drift).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.delivery.lifecycle import VALID_TRANSITIONS
from app.delivery.models import Task
from app.shared.logging import get_logger
from app.shared.metrics import tasks_active

logger = get_logger(__name__)

DEFAULT_INTERVAL_SECONDS = 30.0

# Known lifecycle statuses stay exported at 0 when a bucket empties, so the
# panel shows 0 instead of dropping the series.
TASK_STATUSES: tuple[str, ...] = tuple(VALID_TRANSITIONS)


def refresh_task_status_metrics(session: Session) -> None:
    """Set one gauge sample per task status (unknown statuses included)."""
    rows = session.query(Task.status, func.count(Task.id)).group_by(Task.status).all()
    counts = {str(status): int(count) for status, count in rows}

    for status in TASK_STATUSES:
        tasks_active.labels(status=status).set(counts.pop(status, 0))
    for status, count in counts.items():
        tasks_active.labels(status=status).set(count)


async def task_status_metrics_loop(
    session_factory: Callable[[], Session], interval_seconds: float = DEFAULT_INTERVAL_SECONDS
) -> None:
    """Refresh task gauges forever; failures are logged, never fatal.

    The session factory is injected by the composition root (same pattern as
    the stale reaper) so this module never imports ``SessionLocal``.
    """
    while True:
        await asyncio.sleep(interval_seconds)
        session = session_factory()
        try:
            refresh_task_status_metrics(session)
        except Exception as exc:  # pragma: no cover - defensive, logged
            logger.warning(f"task status metrics refresh failed: {exc}")
        finally:
            session.close()
