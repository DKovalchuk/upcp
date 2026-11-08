"""Tests for task lifecycle state machine — TASK-0072, TASK-0187."""

import pytest
from app.delivery.lifecycle import (
    HUMAN_TRANSITIONS,
    InvalidTransition,
    find_path,
    validate_transition,
)


class TestValidateTransition:
    """Test every valid and invalid transition in the state machine."""

    # --- Valid transitions ---

    def test_backlog_to_ready(self):
        validate_transition("backlog", "ready")

    def test_backlog_to_cancelled(self):
        validate_transition("backlog", "cancelled")

    def test_ready_to_claimed(self):
        validate_transition("ready", "claimed")

    def test_ready_to_backlog(self):
        validate_transition("ready", "backlog")

    def test_ready_to_cancelled(self):
        validate_transition("ready", "cancelled")

    def test_claimed_to_in_progress(self):
        validate_transition("claimed", "in_progress")

    def test_claimed_to_backlog(self):
        """Claim released/expired reverts to backlog."""
        validate_transition("claimed", "backlog")

    def test_in_progress_to_done(self):
        validate_transition("in_progress", "done")

    def test_in_progress_to_blocked(self):
        validate_transition("in_progress", "blocked")

    def test_in_progress_to_needs_clarification(self):
        validate_transition("in_progress", "needs_clarification")

    def test_in_progress_to_ready_for_review(self):
        validate_transition("in_progress", "ready_for_review")

    def test_blocked_to_in_progress(self):
        validate_transition("blocked", "in_progress")

    def test_needs_clarification_to_in_progress(self):
        validate_transition("needs_clarification", "in_progress")

    def test_ready_for_review_to_done(self):
        validate_transition("ready_for_review", "done")

    def test_ready_for_review_to_changes_requested(self):
        validate_transition("ready_for_review", "changes_requested")

    def test_changes_requested_to_in_progress(self):
        validate_transition("changes_requested", "in_progress")

    # --- Invalid transitions ---

    def test_backlog_to_in_progress_invalid(self):
        with pytest.raises(InvalidTransition):
            validate_transition("backlog", "in_progress")

    def test_backlog_to_done_invalid(self):
        with pytest.raises(InvalidTransition):
            validate_transition("backlog", "done")

    def test_done_to_anything_invalid(self):
        with pytest.raises(InvalidTransition):
            validate_transition("done", "in_progress")

    def test_cancelled_to_anything_invalid(self):
        with pytest.raises(InvalidTransition):
            validate_transition("cancelled", "ready")

    def test_claimed_to_done_invalid(self):
        with pytest.raises(InvalidTransition):
            validate_transition("claimed", "done")

    def test_in_progress_to_backlog_invalid(self):
        with pytest.raises(InvalidTransition):
            validate_transition("in_progress", "backlog")

    def test_blocked_to_done_invalid(self):
        with pytest.raises(InvalidTransition):
            validate_transition("blocked", "done")

    def test_unknown_state_invalid(self):
        with pytest.raises(InvalidTransition):
            validate_transition("unknown", "ready")

    def test_to_unknown_state_invalid(self):
        with pytest.raises(InvalidTransition):
            validate_transition("ready", "unknown")


class TestHumanReturns:
    """TASK-0187: humans need returns the agent lifecycle forbids.

    ``validate_transition`` stays strict for PATCH/agent contracts; the
    board/detail move endpoint uses ``HUMAN_TRANSITIONS``.
    """

    @pytest.mark.parametrize(
        "from_status",
        [
            "in_progress",
            "blocked",
            "needs_clarification",
            "ready_for_review",
            "changes_requested",
            "done",
            "cancelled",
        ],
    )
    def test_return_to_backlog_is_allowed_for_humans(self, from_status):
        assert "backlog" in HUMAN_TRANSITIONS[from_status]

    @pytest.mark.parametrize(
        "from_status",
        ["in_progress", "blocked", "needs_clarification", "ready_for_review", "changes_requested"],
    )
    def test_cancel_active_work_is_allowed_for_humans(self, from_status):
        assert "cancelled" in HUMAN_TRANSITIONS[from_status]

    def test_agent_lifecycle_stays_strict(self):
        with pytest.raises(InvalidTransition):
            validate_transition("done", "backlog")
        with pytest.raises(InvalidTransition):
            validate_transition("in_progress", "backlog")


class TestFindPath:
    """Shortest valid path between two statuses — TASK-0187."""

    def test_backlog_to_in_progress_walks_the_claim_path(self):
        assert find_path("backlog", "in_progress", HUMAN_TRANSITIONS) == [
            "ready",
            "claimed",
            "in_progress",
        ]

    def test_same_status_is_an_empty_path(self):
        assert find_path("in_progress", "in_progress", HUMAN_TRANSITIONS) == []

    def test_done_reopens_to_backlog(self):
        assert find_path("done", "backlog", HUMAN_TRANSITIONS) == ["backlog"]

    def test_review_returns_through_changes_requested(self):
        assert find_path("ready_for_review", "in_progress", HUMAN_TRANSITIONS) == [
            "changes_requested",
            "in_progress",
        ]

    def test_unknown_status_has_no_path(self):
        assert find_path("unknown", "backlog", HUMAN_TRANSITIONS) is None
        assert find_path("backlog", "unknown", HUMAN_TRANSITIONS) is None

    def test_agent_graph_cannot_reach_backlog_from_done(self):
        assert find_path("done", "backlog") is None
