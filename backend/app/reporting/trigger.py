"""NotificationTrigger — auto-generate notifications from workflow events.

TASK-0100 S18.1, TASK-0293
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
# Event → (title_template, message_template, default_target)
_EVENT_TEMPLATES: dict[str, tuple[str, str, str]] = {
    "task.claimed": (
        "Task Claimed",
        'Agent "{actor_id}" claimed task "{task_title}"',
        "system",
    ),
    "clarification.asked": (
        "Clarification Needed",
        'New question for task: "{question}"',
        "system",
    ),
    "clarification.answered": (
        "Clarification Answered",
        'Question answered: "{answer}"',
        "system",
    ),
    "evidence.attached": (
        "Evidence Attached",
        'New evidence "{evidence_title}" attached to task',
        "system",
    ),
    "review.completed": (
        "Review Completed",
        'Review verdict: "{verdict}"',
        "system",
    ),
    "review.rejected": (
        "Review Rejected",
        'Review rejected with verdict: "{verdict}"',
        "system",
    ),
    "claim.stale": (
        "Stale Claim Detected",
        'Agent "{agent_id}" claim on "{task_title}" is stale',
        "system",
    ),
    "task.status_changed": (
        "Task Status Changed",
        'Task "{task_title}" moved from "{old_status}" to "{new_status}"',
        "system",
    ),
}


class NotificationTrigger:
    """Creates notifications from workflow events."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _resolve_target(self, entity_type: str, entity_id: str) -> str:
        """Resolve notification target from entity context.

        Falls back to 'system' only when no user can be determined.
        """
        if entity_type == "task":
            from app.delivery.models import Task

            task = self._session.get(Task, entity_id)
            if task and task.assignee_id:
                return task.assignee_id
        return "system"

    def _is_account(self, user_id: str) -> bool:
        """Is ``user_id`` a real user account?

        ``notification.user_id`` is an FK to ``user_account`` in the database
        (migration 0024) even though the model declares a plain string, so
        writing 'system' or an agent id failed at flush time *inside the
        caller's transaction*. That failure was swallowed, the transaction
        stayed aborted, and the caller answered 2xx without persisting
        anything (TASK-0293). Agents have their own inbox table.
        """
        from app.identity.models import User

        return self._session.get(User, user_id) is not None

    def trigger(
        self,
        event_type: str,
        *,
        entity_type: str,
        entity_id: str,
        actor_id: str,
        target_user_id: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> None:
        """Trigger a notification for a workflow event.

        Args:
            event_type: One of the supported event types.
            entity_type: Type of entity (task, clarification, etc.).
            entity_id: ID of the entity.
            actor_id: Who performed the action.
            target_user_id: Who should receive the notification.
            metadata: Extra data for message templating.
        """
        from app.reporting.models import Notification

        title_tpl, msg_tpl, default_target = _EVENT_TEMPLATES.get(
            event_type,
            (event_type.replace(".", " ").title(), event_type, "system"),
        )

        metadata = metadata or {}

        # Format message with available metadata
        try:
            message = msg_tpl.format(actor_id=actor_id, **metadata)
        except KeyError:
            message = msg_tpl

        user_id = target_user_id or self._resolve_target(entity_type, entity_id)
        if not self._is_account(user_id):
            logger.warning(
                "notification skipped: event=%s has no deliverable user (recipient=%s)",
                event_type,
                user_id,
            )
            return

        try:
            notification = Notification(
                user_id=user_id,
                type=event_type,
                title=title_tpl,
                message=message,
                entity_type=entity_type,
                entity_id=entity_id,
            )
            # A delivery failure must roll back only the notification, never
            # the caller's transaction: the claim/status write is the work.
            with self._session.begin_nested():
                self._session.add(notification)
        except Exception:  # noqa: BLE001 — delivery is best-effort by contract
            logger.warning(
                "notification not persisted: event=%s (delivery failed)", event_type, exc_info=True
            )
