"""SPEC-0041: a status write must be conditional (TASK-0275).

The T3 probe measured the defect on a live stand: a claim and a cancel both
land, leaving ``cancelled`` with a live claim. SQLite serialises writers, so a
hermetic test cannot open the same window by racing threads; it opens it the
way the repo already does for the slug race — an out-of-band write between the
service's read and its conditional write.

``apply_status`` is the only path that writes a status, so these tests pin the
contract at that seam and at the two HTTP surfaces.
"""

from __future__ import annotations

import app.delivery.models  # noqa: F401
import app.projects.models  # noqa: F401
import app.structure.models  # noqa: F401
import pytest
from app.delivery.lifecycle import InvalidTransition
from app.delivery.models import Feature, Task, TaskClaim
from app.delivery.service import TaskService, apply_status
from app.delivery.workflow import WorkflowService
from app.projects.models import Project
from app.shared.errors import Conflict
from app.shared.metrics import task_status_conflicts_total
from sqlalchemy import func, select, update


def _seed(db_session, status: str = "ready") -> Task:
    project = Project(name="p", slug="p")
    db_session.add(project)
    db_session.flush()
    feature = Feature(name="f", slug="f", project_id=project.id, status="backlog")
    db_session.add(feature)
    db_session.flush()
    task = Task(title="t", status=status, feature_id=feature.id)
    db_session.add(task)
    db_session.flush()
    return task


def _bump_out_of_band(db_session, task_id: str, status: str) -> None:
    """What the other request does between our read and our write.

    ``synchronize_session=False`` keeps the ORM object in this session at the
    old value: the point of the simulation is a writer whose in-memory status
    no longer matches the row, which is exactly what a second request has.
    """
    db_session.execute(
        update(Task)
        .where(Task.id == task_id)
        .values(status=status)
        .execution_options(synchronize_session=False)
    )
    db_session.flush()


def test_apply_status_writes_when_the_expectation_holds(db_session) -> None:
    task = _seed(db_session)
    apply_status(db_session, task, "claimed", path="claim")
    db_session.flush()
    assert db_session.get(Task, task.id).status == "claimed"


def test_apply_status_rejects_a_stale_status(db_session) -> None:
    task = _seed(db_session)
    _bump_out_of_band(db_session, task.id, "cancelled")
    with pytest.raises(Conflict, match="task state changed: expected 'ready'"):
        apply_status(db_session, task, "claimed", path="claim")


def test_apply_status_writes_nothing_on_conflict(db_session) -> None:
    task = _seed(db_session)
    _bump_out_of_band(db_session, task.id, "cancelled")
    with pytest.raises(Conflict):
        apply_status(db_session, task, "claimed", path="claim")
    db_session.flush()
    db_session.expire_all()
    assert db_session.get(Task, task.id).status == "cancelled"


def test_conflict_increments_the_metric(db_session) -> None:
    task = _seed(db_session)
    _bump_out_of_band(db_session, task.id, "cancelled")
    before = task_status_conflicts_total.labels(path="patch")._value.get()
    with pytest.raises(Conflict):
        TaskService(db_session).update(task.id, status="claimed")
    assert task_status_conflicts_total.labels(path="patch")._value.get() == before + 1


def test_a_lost_claim_leaves_no_claim_row(db_session) -> None:
    """The claim half of R5: when the cancel wins, the loser writes nothing."""
    task = _seed(db_session)
    _bump_out_of_band(db_session, task.id, "cancelled")
    with pytest.raises(Conflict):
        WorkflowService(db_session).claim(task.id, agent_id="a1")
    db_session.flush()
    assert (
        db_session.execute(
            select(func.count()).select_from(TaskClaim).where(TaskClaim.task_id == task.id)
        ).scalar_one()
        == 0
    )


def test_complete_moves_in_progress_to_done(db_session) -> None:
    """The quality gate's own "done" edge keeps working (TASK-0342)."""
    task = _seed(db_session, status="in_progress")
    completed = TaskService(db_session).complete(task.id)
    db_session.flush()
    assert completed.status == "done"


def test_complete_refuses_done_from_ready(db_session) -> None:
    """`done` is a lifecycle edge, not an assignment (TASK-0342).

    The probe `quality-t8-complete-vs-cancel` showed `complete` writing `done`
    from any status: a concurrent cancel was acknowledged and then overwritten.
    """
    task = _seed(db_session, status="ready")
    with pytest.raises(InvalidTransition):
        TaskService(db_session).complete(task.id)
    db_session.flush()
    db_session.expire_all()
    assert db_session.get(Task, task.id).status == "ready"


def test_complete_rejects_a_status_that_changed_under_it(db_session) -> None:
    """The compare-and-set half: the cancel committed first (TASK-0342)."""
    task = _seed(db_session, status="in_progress")
    _bump_out_of_band(db_session, task.id, "cancelled")
    with pytest.raises(Conflict, match="expected 'in_progress'"):
        TaskService(db_session).complete(task.id)
    db_session.flush()
    db_session.expire_all()
    assert db_session.get(Task, task.id).status == "cancelled"


def test_complete_counts_its_conflict(db_session) -> None:
    task = _seed(db_session, status="in_progress")
    _bump_out_of_band(db_session, task.id, "cancelled")
    before = task_status_conflicts_total.labels(path="complete")._value.get()
    with pytest.raises(Conflict):
        TaskService(db_session).complete(task.id)
    assert task_status_conflicts_total.labels(path="complete")._value.get() == before + 1
