"""Task lifecycle state machine — TASK-0072, human moves TASK-0187."""

from collections import deque

VALID_TRANSITIONS: dict[str, set[str]] = {
    "backlog": {"ready", "cancelled"},
    "ready": {"claimed", "backlog", "cancelled"},
    "claimed": {"in_progress", "backlog"},
    "in_progress": {"done", "blocked", "needs_clarification", "ready_for_review"},
    "blocked": {"in_progress"},
    "needs_clarification": {"in_progress"},
    "ready_for_review": {"done", "changes_requested"},
    "changes_requested": {"in_progress"},
    "done": set(),
    "cancelled": set(),
}

# Humans running the board need returns the agent workflow forbids: park an
# active task back in Backlog, cancel work, reopen a closed task, restore a
# cancelled one. Kept separate so ``validate_transition`` (PATCH/agent
# contracts) stays strict — only the web ``/move`` endpoint uses this graph.
HUMAN_TRANSITIONS: dict[str, set[str]] = {
    status: set(nexts) for status, nexts in VALID_TRANSITIONS.items()
}
HUMAN_TRANSITIONS["in_progress"] |= {"backlog", "cancelled"}
HUMAN_TRANSITIONS["blocked"] |= {"backlog", "cancelled"}
HUMAN_TRANSITIONS["needs_clarification"] |= {"backlog", "cancelled"}
HUMAN_TRANSITIONS["ready_for_review"] |= {"backlog", "cancelled"}
HUMAN_TRANSITIONS["changes_requested"] |= {"backlog", "cancelled"}
HUMAN_TRANSITIONS["done"] = {"backlog"}
HUMAN_TRANSITIONS["cancelled"] = {"backlog"}


class InvalidTransition(Exception):
    """Raised when a task status transition is not allowed."""

    def __init__(self, from_status: str, to_status: str) -> None:
        self.from_status = from_status
        self.to_status = to_status
        super().__init__(f"Cannot transition from '{from_status}' to '{to_status}'")


def validate_transition(from_status: str, to_status: str) -> None:
    """Validate that a status transition is allowed.

    Raises InvalidTransition if the transition is not in VALID_TRANSITIONS.
    """
    allowed = VALID_TRANSITIONS.get(from_status)
    if allowed is None:
        raise InvalidTransition(from_status, to_status)
    if to_status not in allowed:
        raise InvalidTransition(from_status, to_status)


def find_path(
    from_status: str,
    to_status: str,
    transitions: dict[str, set[str]] | None = None,
) -> list[str] | None:
    """Return the shortest status path (excluding ``from_status``), or None.

    Breadth-first and deterministic (neighbours sorted) so the same move
    always records the same path in the audit event.
    """
    graph = VALID_TRANSITIONS if transitions is None else transitions
    if from_status not in graph or to_status not in graph:
        return None
    if from_status == to_status:
        return []

    queue: deque[tuple[str, list[str]]] = deque([(from_status, [])])
    visited = {from_status}
    while queue:
        current, path = queue.popleft()
        for nxt in sorted(graph[current]):
            if nxt in visited:
                continue
            next_path = [*path, nxt]
            if nxt == to_status:
                return next_path
            visited.add(nxt)
            queue.append((nxt, next_path))
    return None
