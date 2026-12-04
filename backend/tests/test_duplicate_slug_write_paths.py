"""Every write path that can hit a slug unique index answers 409, not 500.

TASK-0227 fixed ``create`` for projects and features. The same class stays open
on ``update`` (projects/components/modules pre-check then flush — TOCTOU; and
features do not check the slug at all) and on ``create`` for components and
modules (they still use the bare ``query → add → flush`` pattern).

The racing request is simulated the same way as in ``test_slug_conflict_race``:
``Session.flush`` raises the ``IntegrityError`` the index would raise, on the
flush that carries the changed row. Since TASK-0291 the index also exists in
the model schema, but a single-threaded test still cannot open the window.
"""

from __future__ import annotations

import app.delivery.models  # noqa: F401  register metadata
import app.projects.models  # noqa: F401
import app.structure.models  # noqa: F401
import pytest
from app.api.v1.delivery import router as delivery_router
from app.api.v1.projects import router as projects_router
from app.api.v1.structure import router as structure_router
from app.delivery.models import Feature
from app.projects.models import Project
from app.shared.database import Base, get_session
from app.shared.errors import register_error_handlers
from app.structure.models import Component, Module
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.conftest import _override_session
from tests.conftest import _test_engine as _engine

KINDS = ("project", "feature", "component", "module")
CREATE_PATH = {
    "project": "/api/v1/projects",
    "feature": "/api/v1/projects/{project_id}/features",
    "component": "/api/v1/projects/{project_id}/components",
    "module": "/api/v1/components/{component_id}/modules",
}
UPDATE_PATH = {
    "project": "/api/v1/projects/{id}",
    "feature": "/api/v1/features/{id}",
    "component": "/api/v1/components/{id}",
    "module": "/api/v1/modules/{id}",
}
MODEL = {"project": Project, "feature": Feature, "component": Component, "module": Module}
EXPECTED_DETAIL = {
    "project": "slug 'taken' already exists",
    "feature": "slug 'taken' already exists in project",
    "component": "slug 'taken' already exists in project",
    "module": "slug 'taken' already exists in component",
}


def _client() -> TestClient:
    Base.metadata.drop_all(bind=_engine)
    Base.metadata.create_all(bind=_engine)
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(projects_router, prefix="/api/v1")
    app.include_router(delivery_router, prefix="/api/v1")
    app.include_router(structure_router, prefix="/api/v1")
    app.dependency_overrides[get_session] = _override_session
    return TestClient(app, raise_server_exceptions=False)


def _seed(client: TestClient, kind: str) -> dict[str, str]:
    """Create the parents a resource needs, returning the ids for the URL."""
    ids: dict[str, str] = {}
    if kind in {"feature", "component", "module"}:
        ids["project_id"] = client.post("/api/v1/projects", json={"name": "P"}).json()["id"]
    if kind == "module":
        ids["component_id"] = client.post(
            f"/api/v1/projects/{ids['project_id']}/components", json={"name": "C"}
        ).json()["id"]
    return ids


def _create(client: TestClient, kind: str, slug: str, ids: dict[str, str]) -> dict:
    response = client.post(
        CREATE_PATH[kind].format(**ids), json={"name": f"n-{slug}", "slug": slug}
    )
    assert response.status_code == 201, response.text
    return response.json()


def _fail_next_flush(monkeypatch: pytest.MonkeyPatch, model: type[object], message: str) -> None:
    """Arm one IntegrityError on the flush that carries a ``model`` row."""
    real_flush = Session.flush
    armed = {"fired": False}

    def flush(self: Session, *args: object, **kwargs: object) -> None:
        touched = any(isinstance(obj, model) for obj in (*self.new, *self.dirty))
        if touched and not armed["fired"]:
            armed["fired"] = True
            raise IntegrityError("INSERT INTO ...", {}, Exception(message))
        real_flush(self, *args, **kwargs)

    monkeypatch.setattr(Session, "flush", flush)


@pytest.mark.parametrize("kind", KINDS)
def test_duplicate_slug_on_create_is_409(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The racing INSERT loses the index race — that is a conflict, not a bug."""
    client = _client()
    ids = _seed(client, kind)
    _fail_next_flush(monkeypatch, MODEL[kind], f"UNIQUE constraint failed: {kind}.slug")

    response = client.post(CREATE_PATH[kind].format(**ids), json={"name": "X", "slug": "taken"})

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == EXPECTED_DETAIL[kind]


@pytest.mark.parametrize("kind", KINDS)
def test_duplicate_slug_on_update_is_409(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The racing UPDATE loses the index race — same conflict, same message."""
    client = _client()
    ids = _seed(client, kind)
    created = _create(client, kind, "before", ids)
    _fail_next_flush(monkeypatch, MODEL[kind], f"UNIQUE constraint failed: {kind}.slug")

    response = client.patch(
        UPDATE_PATH[kind].format(id=created["id"], **ids), json={"slug": "taken"}
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == EXPECTED_DETAIL[kind]


def test_feature_update_duplicate_slug_is_409_without_a_db_error() -> None:
    """Two features in one project: renaming onto the sibling's slug is a plain 409."""
    client = _client()
    project_id = client.post("/api/v1/projects", json={"name": "P"}).json()["id"]
    client.post(f"/api/v1/projects/{project_id}/features", json={"name": "A", "slug": "taken"})
    other = client.post(f"/api/v1/projects/{project_id}/features", json={"name": "B"}).json()

    response = client.patch(f"/api/v1/features/{other['id']}", json={"slug": "taken"})

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "slug 'taken' already exists in project"


@pytest.mark.parametrize("kind", KINDS)
def test_conflict_message_matches_the_pre_check(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """A client must not be able to tell the pre-check path from the index path."""
    sequential_client = _client()
    ids = _seed(sequential_client, kind)
    _create(sequential_client, kind, "taken", ids)
    sequential = sequential_client.post(
        CREATE_PATH[kind].format(**ids), json={"name": "Y", "slug": "taken"}
    )

    raced_client = _client()
    raced_ids = _seed(raced_client, kind)
    _fail_next_flush(monkeypatch, MODEL[kind], f"UNIQUE constraint failed: {kind}.slug")
    raced = raced_client.post(
        CREATE_PATH[kind].format(**raced_ids), json={"name": "Z", "slug": "taken"}
    )

    assert sequential.status_code == raced.status_code == 409
    assert sequential.json() == raced.json()


def test_foreign_key_violation_is_not_masked_as_a_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A broken parent reference must keep its own meaning (500), not become 409."""
    client = _client()
    project_id = client.post("/api/v1/projects", json={"name": "P"}).json()["id"]
    _fail_next_flush(monkeypatch, Feature, "FOREIGN KEY constraint failed")

    response = client.post(
        f"/api/v1/projects/{project_id}/features", json={"name": "F", "slug": "fresh"}
    )

    assert response.status_code == 500, response.text
