"""Tests for NotificationTrigger — TASK-0100 S18.1, TASK-0293.

A notification is a *user* inbox row: `notification.user_id` is an FK to
`user_account` (migration 0024). A recipient that is not an account — the
old `'system'` fallback, or an agent id in `task.assignee_id` — cannot be
delivered, so it is skipped instead of failing at flush time inside the
caller's transaction (TASK-0293: a swallowed flush error left the claim
request committed nowhere but answered 2xx).
"""

import pytest
from app.delivery.models import Feature, Task  # noqa: F401
from app.projects.models import Project  # noqa: F401
from app.reporting.models import Notification
from app.reporting.trigger import NotificationTrigger
from app.shared.database import Base

from tests.conftest import _test_engine, _TestSession

USER = "user-1"


@pytest.fixture()
def _db():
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

    Base.metadata.drop_all(bind=_test_engine)
    Base.metadata.create_all(bind=_test_engine)
    yield
    Base.metadata.drop_all(bind=_test_engine)


@pytest.fixture()
def session(_db):
    s = _TestSession()
    yield s
    s.close()


@pytest.fixture()
def trigger(session):
    return NotificationTrigger(session)


@pytest.fixture()
def recipient(seed_subject):
    return seed_subject(USER)


def _task(session, assignee_id: str) -> str:
    """project → feature → task, with ``assignee_id`` (user or agent id)."""
    from app.shared.text import new_id

    project_id, feature_id, task_id = new_id(), new_id(), new_id()
    session.add(Project(id=project_id, name="P", slug=f"p-{project_id}"))
    session.flush()
    session.add(Feature(id=feature_id, project_id=project_id, name="F", slug=f"f-{feature_id}"))
    session.flush()
    session.add(Task(id=task_id, feature_id=feature_id, title="T", assignee_id=assignee_id))
    session.flush()
    return task_id


class TestNotificationTrigger:
    def test_task_claimed(self, trigger, session, recipient):
        trigger.trigger(
            "task.claimed",
            entity_type="task",
            entity_id="t1",
            actor_id="agent-1",
            target_user_id=USER,
            metadata={"task_title": "Build API"},
        )
        session.commit()
        notifs = session.query(Notification).all()
        assert len(notifs) == 1
        assert notifs[0].type == "task.claimed"
        assert notifs[0].entity_type == "task"
        assert notifs[0].entity_id == "t1"
        assert "Build API" in notifs[0].message

    def test_clarification_asked(self, trigger, session, recipient):
        trigger.trigger(
            "clarification.asked",
            entity_type="task",
            entity_id="t1",
            actor_id="reviewer-1",
            target_user_id=USER,
            metadata={"question": "What framework?"},
        )
        session.commit()
        notifs = session.query(Notification).all()
        assert len(notifs) == 1
        assert notifs[0].type == "clarification.asked"
        assert notifs[0].user_id == USER
        assert "What framework?" in notifs[0].message

    def test_clarification_answered(self, trigger, session, recipient):
        trigger.trigger(
            "clarification.answered",
            entity_type="task",
            entity_id="t1",
            actor_id="agent-1",
            target_user_id=USER,
            metadata={"answer": "React"},
        )
        session.commit()
        notifs = session.query(Notification).all()
        assert len(notifs) == 1
        assert notifs[0].type == "clarification.answered"
        assert notifs[0].user_id == USER

    def test_evidence_attached(self, trigger, session, recipient):
        trigger.trigger(
            "evidence.attached",
            entity_type="task",
            entity_id="t1",
            actor_id="agent-1",
            target_user_id=USER,
            metadata={"evidence_title": "Test Results"},
        )
        session.commit()
        notifs = session.query(Notification).all()
        assert len(notifs) == 1
        assert notifs[0].type == "evidence.attached"
        assert "Test Results" in notifs[0].message

    def test_review_completed(self, trigger, session, recipient):
        trigger.trigger(
            "review.completed",
            entity_type="task",
            entity_id="t1",
            actor_id="reviewer-1",
            target_user_id=USER,
            metadata={"verdict": "approve"},
        )
        session.commit()
        notifs = session.query(Notification).all()
        assert len(notifs) == 1
        assert notifs[0].type == "review.completed"
        assert notifs[0].user_id == USER

    def test_review_rejected(self, trigger, session, recipient):
        trigger.trigger(
            "review.rejected",
            entity_type="task",
            entity_id="t1",
            actor_id="reviewer-1",
            target_user_id=USER,
            metadata={"verdict": "reject"},
        )
        session.commit()
        notifs = session.query(Notification).all()
        assert len(notifs) == 1
        assert notifs[0].type == "review.rejected"
        assert notifs[0].user_id == USER

    def test_claim_stale(self, trigger, session, recipient):
        trigger.trigger(
            "claim.stale",
            entity_type="task",
            entity_id="t1",
            actor_id="system",
            target_user_id=USER,
            metadata={"agent_id": "agent-1", "task_title": "Build API"},
        )
        session.commit()
        notifs = session.query(Notification).all()
        assert len(notifs) == 1
        assert notifs[0].type == "claim.stale"
        assert "agent-1" in notifs[0].message

    def test_task_status_changed(self, trigger, session, recipient):
        trigger.trigger(
            "task.status_changed",
            entity_type="task",
            entity_id="t1",
            actor_id="agent-1",
            target_user_id=USER,
            metadata={
                "old_status": "backlog",
                "new_status": "in_progress",
                "task_title": "Build API",
            },
        )
        session.commit()
        notifs = session.query(Notification).all()
        assert len(notifs) == 1
        assert notifs[0].type == "task.status_changed"
        assert "in_progress" in notifs[0].message

    def test_resolution_prefers_the_task_assignee(self, trigger, session, recipient):
        task_id = _task(session, assignee_id=USER)
        trigger.trigger("task.claimed", entity_type="task", entity_id=task_id, actor_id="agent-1")
        session.commit()
        notifs = session.query(Notification).all()
        assert [n.user_id for n in notifs] == [USER]

    def test_trigger_no_target_uses_system_user(self, trigger, session):
        """TASK-0293: `system` is not an account — the row is undeliverable.

        The database FK targets `user_account`, so writing 'system' failed at
        flush time inside the caller's transaction and the swallowed error
        poisoned the claim request (2xx without a persisted claim).
        """
        trigger.trigger(
            "task.claimed",
            entity_type="task",
            entity_id="t1",
            actor_id="agent-1",
        )
        assert session.query(Notification).count() == 0
        session.commit()  # the caller's transaction is still usable

    def test_an_agent_assignee_is_not_a_user_inbox(self, trigger, session):
        """`assignee_type=agent` tasks point at agent ids — they have their own inbox."""
        task_id = _task(session, assignee_id="agent-9")
        trigger.trigger("task.claimed", entity_type="task", entity_id=task_id, actor_id="agent-1")
        assert session.query(Notification).count() == 0
        session.commit()

    def test_a_delivery_failure_never_breaks_the_caller(
        self, trigger, session, recipient, monkeypatch
    ):
        """Delivery is best-effort: a failure may not touch the claim itself."""
        import app.reporting.models as reporting_models

        class Boom:
            def __init__(self, **kwargs):
                raise RuntimeError("notification backend is down")

        monkeypatch.setattr(reporting_models, "Notification", Boom)
        trigger.trigger(
            "clarification.asked",
            entity_type="task",
            entity_id="t1",
            actor_id="reviewer-1",
            target_user_id="user-1",
        )
        session.commit()  # still usable after the swallowed failure
