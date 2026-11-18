"""Turn a unique-constraint rejection into the domain ``Conflict``.

The pre-check in a service ("does this slug exist?") reads before the write, so
two requests can both pass it and let the unique index decide. Without a
handler the loser reaches the client as a 500 (TASK-0227 for two create paths,
TASK-0290 for the rest).

Only a *unique* violation is a conflict: an FK or CHECK failure keeps its own
meaning — a feature created against a project that is not committed yet must
not answer "slug already exists".
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.shared.errors import Conflict


@contextmanager
def conflict_on_unique(session: Session, message: str) -> Iterator[None]:
    """Run the write in ``with``; a unique rejection becomes ``Conflict(message)``.

    The session is rolled back before the exception leaves: after
    ``IntegrityError`` the transaction is unusable, and the caller's teardown
    commit must not inherit it.
    """
    try:
        yield
    except IntegrityError as exc:
        session.rollback()
        # SQLite: "UNIQUE constraint failed: …"; Postgres: "duplicate key value
        # violates unique constraint …" — both carry the word, nothing else does.
        if "unique" not in str(exc.orig).lower():
            raise
        raise Conflict(message) from exc
