"""POST /api/v1/tasks/{task_id}/move — board moves walk the lifecycle (TASK-0187).

The kanban board must move a task from Backlog to In Progress even though
``backlog → in_progress`` is not a direct edge of the agent lifecycle. The
move endpoint resolves the shortest path, applies the final status once and
publishes a single ``task.status_changed`` event. ``PATCH`` stays strict.
"""

from __future__ import annotations

import app.audit.models  # noqa: F401
import app.delivery.models  # noqa: F401
import app.gitread.models  # noqa: F401
import app.identity.agents  # noqa: F401
import app.identity.models  # noqa: F401
import app.identity.rbac  # noqa: F401
import app.projects.models  # noqa: F401
import app.quality.models  # noqa: F401
import app.reporting.models  # noqa: F401
import app.structure.models  # noqa: F401
import pytest
from app.api.v1.delivery import router as delivery_router
from app.api.v1.projects import router as projects_router
from app.delivery.models import Task
from app.shared.database import Base, get_session
from app.shared.errors import register_error_handlers
from app.shared.events import event_bus
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.conftest import _override_session, _test_engine, _TestSession


def _make_app(*routers: object) -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)
    for router in routers:
        app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_session] = _override_session
    return app


def _seed_task(status: str) -> tuple[TestClient, str]:
    Base.metadata.drop_all(bind=_test_engine)
    Base.metadata.create_all(bind=_test_engine)
    client = TestClient(_make_app(projects_router, delivery_router), raise_server_exceptions=False)
    pid = client.post("/api/v1/projects", json={"name": "P"}).json()["id"]
    fid = client.post(f"/api/v1/projects/{pid}/features", json={"name": "F"}).json()["id"]
    tid = client.post(
        f"/api/v1/features/{fid}/tasks", json={"title": "T", "status": status}
    ).json()["id"]
    return client, tid


def _status(task_id: str) -> str:
    session = _TestSession()
    try:
        return session.get(Task, task_id).status
    finally:
        session.close()


@pytest.fixture()
def captured_events():
    events: list[dict[str, object]] = []

    def handler(**kwargs: object) -> None:
        events.append(kwargs)

    event_bus.subscribe("task.status_changed", handler)
    try:
        yield events
    finally:
        event_bus.unsubscribe("task.status_changed", handler)


class TestMoveTask:
    def test_backlog_to_in_progress_moves_and_publishes_one_event(
        self, captured_events: list[dict[str, object]]
    ) -> None:
        client, tid = _seed_task("backlog")

        resp = client.post(f"/api/v1/tasks/{tid}/move", json={"status": "in_progress"})

        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "in_progress"
        assert _status(tid) == "in_progress"
        assert len(captured_events) == 1
        metadata = captured_events[0]["metadata"]
        assert metadata["old_status"] == "backlog"
        assert metadata["new_status"] == "in_progress"
        assert metadata["path"] == ["ready", "claimed", "in_progress"]

    def test_done_reopens_to_backlog(self, captured_events: list[dict[str, object]]) -> None:
        client, tid = _seed_task("done")

        resp = client.post(f"/api/v1/tasks/{tid}/move", json={"status": "backlog"})

        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "backlog"
        assert captured_events[0]["metadata"]["old_status"] == "done"

    def test_same_status_is_a_noop(self, captured_events: list[dict[str, object]]) -> None:
        client, tid = _seed_task("in_progress")

        resp = client.post(f"/api/v1/tasks/{tid}/move", json={"status": "in_progress"})

        assert resp.status_code == 200
        assert resp.json()["status"] == "in_progress"
        assert captured_events == []

    def test_hyphenated_status_is_rejected_by_schema(self) -> None:
        client, tid = _seed_task("backlog")

        resp = client.post(f"/api/v1/tasks/{tid}/move", json={"status": "in-progress"})

        assert resp.status_code == 422

    def test_unknown_task_returns_404(self) -> None:
        client, _tid = _seed_task("backlog")

        resp = client.post("/api/v1/tasks/nope/move", json={"status": "backlog"})

        assert resp.status_code == 404

    def test_patch_remains_strict_for_agents(self) -> None:
        """Regression: only /move may reopen; PATCH keeps the 422 contract."""
        client, tid = _seed_task("done")

        resp = client.patch(f"/api/v1/tasks/{tid}", json={"status": "backlog"})

        assert resp.status_code == 422
        assert "Cannot transition" in resp.json()["detail"]
