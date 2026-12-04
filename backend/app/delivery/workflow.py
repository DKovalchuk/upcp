"""Agent workflow service — claim, release, heartbeat, progress, clarifications.

TASK-0074, TASK-0099
"""

import logging
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.delivery.lifecycle import validate_transition
from app.delivery.models import ClarificationRequest, Heartbeat, Task, TaskClaim
from app.delivery.service import apply_status
from app.shared.errors import Conflict, NotFound
from app.shared.events import event_bus
from app.shared.integrity import conflict_on_unique
from app.shared.metrics import claims_total, heartbeat_total
from app.shared.text import new_id

logger = logging.getLogger(__name__)


class WorkflowService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _active_claim(self, task_id: str) -> TaskClaim | None:
        return self._session.query(TaskClaim).filter_by(task_id=task_id, state="active").first()

    def claim(
        self,
        task_id: str,
        *,
        agent_id: str,
        context_snapshot: str | None = None,
    ) -> TaskClaim:
        """Claim a ready task for an agent."""
        task = self._session.get(Task, task_id)
        if task is None:
            claims_total.labels(result="not_found").inc()
            raise NotFound(f"task '{task_id}' not found")

        if task.status != "ready":
            claims_total.labels(result="conflict").inc()
            raise Conflict(f"task is '{task.status}', must be 'ready' to claim")

        existing = self._active_claim(task_id)
        if existing is not None:
            claims_total.labels(result="conflict").inc()
            raise Conflict("task is already claimed")

        # SPEC-0041: the status is the serialisation point. The conditional
        # write happens before the claim row exists, so a loser leaves no
        # trace; the partial unique index below stays as a second guard.
        validate_transition(task.status, "claimed")
        apply_status(self._session, task, "claimed", path="claim")

        claim = TaskClaim(
            id=new_id(),
            task_id=task_id,
            agent_id=agent_id,
            state="active",
            context_snapshot=context_snapshot,
        )
        self._session.add(claim)
        with conflict_on_unique(self._session, "task is already claimed"):
            self._session.flush()

        event_bus.publish(
            "task.claimed",
            session=self._session,
            entity_type="task",
            entity_id=task_id,
            actor_id=agent_id,
            metadata={"task_title": task.title},
        )

        claims_total.labels(result="success").inc()
        return claim

    def release(self, task_id: str, *, agent_id: str) -> None:
        """Release an agent's claim on a task."""
        task = self._session.get(Task, task_id)
        if task is None:
            raise NotFound(f"task '{task_id}' not found")

        claim = self._session.query(TaskClaim).filter_by(task_id=task_id, state="active").first()
        if claim is None:
            raise NotFound("no active claim on this task")

        if claim.agent_id != agent_id:
            raise Conflict("only the claiming agent can release")

        claim.state = "released"
        claim.released_at = datetime.now(UTC)
        validate_transition(task.status, "backlog")
        task.status = "backlog"
        self._session.flush()

    def heartbeat(
        self,
        task_id: str,
        *,
        agent_id: str,
        progress_percent: int,
        current_step: str,
        next_step: str,
        blockers: str | None = None,
        eta: str | None = None,
    ) -> Heartbeat:
        """Send a heartbeat on a claimed task."""
        try:
            claim = self._get_active_claim(task_id, agent_id)
            self._validate_progress(progress_percent)
        except NotFound:
            heartbeat_total.labels(status="not_claimed").inc()
            raise
        except Conflict:
            heartbeat_total.labels(status="conflict").inc()
            raise

        hb = Heartbeat(
            id=new_id(),
            claim_id=claim.id,
            progress_percent=progress_percent,
            current_step=current_step,
            next_step=next_step,
            blockers=blockers,
            eta=eta,
        )
        self._session.add(hb)
        claim.last_heartbeat_at = datetime.now(UTC)
        self._session.flush()
        heartbeat_total.labels(status="success").inc()
        return hb

    def progress(
        self,
        task_id: str,
        *,
        agent_id: str,
        progress_percent: int,
    ) -> Heartbeat:
        """Update progress on a claimed task."""
        claim = self._get_active_claim(task_id, agent_id)
        self._validate_progress(progress_percent)

        hb = Heartbeat(
            id=new_id(),
            claim_id=claim.id,
            progress_percent=progress_percent,
            current_step="progress",
            next_step="continue",
        )
        self._session.add(hb)
        claim.last_heartbeat_at = datetime.now(UTC)
        self._session.flush()
        return hb

    @staticmethod
    def _validate_progress(progress_percent: int) -> None:
        if not 0 <= progress_percent <= 100:
            raise Conflict(f"progress_percent must be 0-100, got {progress_percent}")

    def _get_active_claim(self, task_id: str, agent_id: str) -> TaskClaim:
        """Get active claim, verifying ownership."""
        claim = self._session.query(TaskClaim).filter_by(task_id=task_id, state="active").first()
        if claim is None:
            raise NotFound("no active claim on this task")
        if claim.agent_id != agent_id:
            raise Conflict("not your claim")
        return claim

    # ── Clarification ──────────────────────────────────────────────

    def create_clarification(
        self,
        task_id: str,
        *,
        agent_id: str,
        question: str,
        context: str | None = None,
        blocking: bool = False,
    ) -> ClarificationRequest:
        """Agent creates a clarification request on a claimed task."""
        task = self._session.get(Task, task_id)
        if task is None:
            raise NotFound(f"task '{task_id}' not found")

        self._get_active_claim(task_id, agent_id)

        cr = ClarificationRequest(
            id=new_id(),
            task_id=task_id,
            author_type="agent",
            author_id=agent_id,
            question=question,
            context=context,
            blocking=blocking,
        )
        self._session.add(cr)

        if blocking:
            validate_transition(task.status, "needs_clarification")
            task.status = "needs_clarification"

        self._session.flush()

        event_bus.publish(
            "clarification.asked",
            session=self._session,
            entity_type="task",
            entity_id=task_id,
            actor_id=agent_id,
            metadata={"question": question},
        )

        return cr

    def answer_clarification(
        self,
        clarification_id: str,
        *,
        answered_by: str,
        answer: str,
    ) -> ClarificationRequest:
        """Answer an open clarification request."""
        cr = self._session.get(ClarificationRequest, clarification_id)
        if cr is None:
            raise NotFound(f"clarification '{clarification_id}' not found")

        if cr.state != "open":
            raise Conflict(f"clarification is '{cr.state}', can only answer 'open' ones")

        cr.state = "answered"
        cr.answer = answer
        cr.answered_by = answered_by
        cr.answered_at = datetime.now(UTC)

        if cr.blocking:
            task = self._session.get(Task, cr.task_id)
            if task is not None:
                validate_transition(task.status, "in_progress")
                task.status = "in_progress"

        self._session.flush()

        event_bus.publish(
            "clarification.answered",
            session=self._session,
            entity_type="task",
            entity_id=cr.task_id,
            actor_id=answered_by,
            target_user_id=cr.author_id,
            metadata={"answer": answer},
        )

        return cr

    def resolve_clarification(self, clarification_id: str) -> ClarificationRequest:
        """Resolve an answered clarification request."""
        cr = self._session.get(ClarificationRequest, clarification_id)
        if cr is None:
            raise NotFound(f"clarification '{clarification_id}' not found")

        if cr.state != "answered":
            raise Conflict(f"clarification is '{cr.state}', can only resolve 'answered' ones")

        cr.state = "resolved"
        self._session.flush()
        return cr
