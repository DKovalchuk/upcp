"""A duplicate slug created concurrently must be a 409, not a 500 (TASK-0227).

The race contour (run ``20261114T064055Z-smoke``) saw 3 of 8 parallel
``POST /api/v1/projects`` with one slug answer 500: both requests pass the
``query → if existing`` pre-check, then the second ``flush`` hits the unique
index. ``IntegrityError`` had no handler anywhere in ``backend/app``, so the
database rejection reached the client as an internal error.

The pre-check window cannot be opened deterministically from a hermetic test
(SQLite serialises writers: the racing flush would block or land after the
other commit), so ``Session.flush`` is replaced by a one-shot that raises the
same ``IntegrityError`` the unique index raises — exactly what the racing
request does at that line. Since TASK-0291 the index itself also exists in the
model-built schema (``test_schema_unique_parity.py``); the sentinel stays
because the timing, not the constraint, is what a single-threaded test lacks.
"""

from __future__ import annotations

import app.delivery.models  # noqa: F401  register Feature metadata
import app.projects.models  # noqa: F401
import app.structure.models  # noqa: F401
import pytest
from app.api.v1.delivery import router as delivery_router
from app.api.v1.projects import router as projects_router
from app.delivery.models import Feature
from app.projects.models import Project
from app.shared.database import Base, get_session
from app.shared.errors import register_error_handlers
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.conftest import _override_session
from tests.conftest import _test_engine as _engine


def _app() -> FastAPI:
    Base.metadata.drop_all(bind=_engine)
    Base.metadata.create_all(bind=_engine)
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(projects_router, prefix="/api/v1")
    app.include_router(delivery_router, prefix="/api/v1")
    app.dependency_overrides[get_session] = _override_session
    return app


def _client() -> TestClient:
    # raise_server_exceptions=False so the red run reports the 500 the client
    # actually saw instead of propagating the IntegrityError into pytest.
    return TestClient(_app(), raise_server_exceptions=False)


def _fail_the_next_flush(
    monkeypatch: pytest.MonkeyPatch, message: str, model: type[object]
) -> None:
    """Arm one ``IntegrityError`` on the flush that INSERTs ``model``.

    Only that flush is armed — the request also flushes rows from other
    services (permission/audit), and those must not be the ones to fail.
    """
    real_flush = Session.flush
    armed = {"fired": False}

    def flush(self: Session, *args: object, **kwargs: object) -> None:
        pending = any(isinstance(obj, model) for obj in self.new)
        if pending and not armed["fired"]:
            armed["fired"] = True
            raise IntegrityError("INSERT INTO ...", {}, Exception(message))
        real_flush(self, *args, **kwargs)

    monkeypatch.setattr(Session, "flush", flush)


def test_project_slug_conflict_returns_409_on_integrity_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client()
    _fail_the_next_flush(monkeypatch, "UNIQUE constraint failed: project.slug", Project)

    resp = client.post("/api/v1/projects", json={"name": "Race", "slug": "race"})

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "slug 'race' already exists"


def test_project_conflict_message_matches_the_sequential_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The client must not be able to tell the two paths apart."""
    client = _client()
    client.post("/api/v1/projects", json={"name": "Race", "slug": "race"})
    sequential = client.post("/api/v1/projects", json={"name": "Race 2", "slug": "race"})

    _fail_the_next_flush(monkeypatch, "UNIQUE constraint failed: project.slug", Project)
    concurrent = client.post("/api/v1/projects", json={"name": "Race 3", "slug": "race"})

    assert sequential.status_code == concurrent.status_code == 409
    assert sequential.json() == concurrent.json()


def test_feature_slug_conflict_returns_409_on_integrity_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client()
    project_id = client.post("/api/v1/projects", json={"name": "P"}).json()["id"]
    _fail_the_next_flush(
        monkeypatch, "UNIQUE constraint failed: feature.project_id, feature.slug", Feature
    )

    resp = client.post(
        f"/api/v1/projects/{project_id}/features", json={"name": "Auth", "slug": "auth"}
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "slug 'auth' already exists in project"


def test_create_after_conflict_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    """The session must be usable again — a 409 may not poison its request."""
    client = _client()
    _fail_the_next_flush(monkeypatch, "UNIQUE constraint failed: project.slug", Project)

    conflicted = client.post("/api/v1/projects", json={"name": "Race", "slug": "race"})
    assert conflicted.status_code == 409

    retried = client.post("/api/v1/projects", json={"name": "Race Two", "slug": "race-two"})
    assert retried.status_code == 201, retried.text


def test_non_unique_integrity_error_is_not_masked_as_a_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only a unique violation is a slug conflict; an FK failure stays a 500."""
    client = _client()
    _fail_the_next_flush(monkeypatch, "FOREIGN KEY constraint failed", Project)

    resp = client.post("/api/v1/projects", json={"name": "Boom", "slug": "boom"})

    assert resp.status_code == 500, resp.text
