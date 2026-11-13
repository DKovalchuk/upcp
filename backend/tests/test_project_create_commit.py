"""Regression: POST /projects must persist BEFORE the endpoint returns (TASK-0210).

Production `get_session` commits in the yield-teardown, which runs AFTER the
response — so a client that chains "create a project → create a dependent row"
races the commit. Observed in develop pipeline #661 (quality:gate perf smoke):
`POST /api/v1/projects/<uuid>/features` → 500, 1 of 363 SLOs, while
`GET …/features` silently answers `[]` for a project that is not visible yet.

Same class already fixed for features (TASK-0140) and auth (TASK-0142);
`create_project` was never covered.

Each test uses a file-backed SQLite with two independent engines:
session A mimics the request session (teardown not yet run), engine B
mimics the client's very next request arriving immediately after the 201.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import app.delivery.models  # noqa: F401  register Feature metadata
import pytest
from app.api.v1.projects import create_project
from app.projects.schemas import ProjectCreate
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session

PROJECT_NAME = "Race Probe"


def _enable_fk(dbapi_conn, _record) -> None:  # noqa: ANN001
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture()
def db_pair(tmp_path: Path) -> Generator[tuple[Engine, Engine], None, None]:
    """Two engines (=> two real connections) over the same SQLite file."""
    url = f"sqlite:///{tmp_path}/project_commit.db"
    engine_a = create_engine(url)
    engine_b = create_engine(url)
    for engine in (engine_a, engine_b):
        event.listens_for(engine, "connect")(_enable_fk)
    from app.shared.database import Base

    Base.metadata.create_all(bind=engine_a)
    yield engine_a, engine_b
    engine_a.dispose()
    engine_b.dispose()


def _create_project(session_a: Session) -> str:
    response = create_project(body=ProjectCreate(name=PROJECT_NAME), session=session_a)
    return str(response.id)


def test_project_row_is_visible_before_the_response_returns(
    db_pair: tuple[Engine, Engine],
) -> None:
    engine_a, engine_b = db_pair
    session_a = Session(engine_a, expire_on_commit=False)

    project_id = _create_project(session_a)

    with engine_b.connect() as conn:
        row = conn.execute(
            text("SELECT 1 FROM project WHERE id = :id"), {"id": project_id}
        ).fetchone()
    assert row is not None, (
        "create_project returned 201 while the row is still uncommitted — "
        "the client's immediate dependent POST sees nothing (pipeline #661: "
        "POST /projects/<id>/features → 500)"
    )
    session_a.close()


def test_create_project_leaves_no_open_transaction(
    db_pair: tuple[Engine, Engine],
) -> None:
    """Same contract, stated at the session level.

    SQLite serialises writers, so the FK insert from connection B cannot be
    reproduced here (it would hit SQLITE_BUSY instead of the Postgres FK
    violation seen in #661); the equivalent and DB-agnostic assertion is
    that the endpoint already committed by the time it returns — an open
    transaction at this point is exactly what the client races against.
    """
    engine_a, _engine_b = db_pair
    session_a = Session(engine_a, expire_on_commit=False)

    _create_project(session_a)

    assert not session_a.in_transaction(), (
        "create_project returned while its transaction is still open — the "
        "yield-teardown commit has not run yet"
    )
    session_a.close()
