"""Unit tests for the contour oracles (SPEC-0036, TASK-0219).

Oracles decide verdicts by code (D6), so they are the cheapest place to pin
the contract: exactly-one-winner semantics, server errors are not conflicts,
and a broken stand is `env`, never a product bug.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))
REPO_ROOT = Path(__file__).resolve().parents[2]

from race.oracles import (  # noqa: E402
    ORACLES,
    Observation,
    o1_created_row_is_visible,
    o2_accepted_changes_are_visible,
    o3_mutually_exclusive_transitions,
    o6_success_then_visible,
    o7_exclusive_targets_are_serialised,
)

CREATE = Observation("POST", "/api/v1/projects", 201, connection="A")
WRITE = Observation("POST", "/api/v1/projects", 201, connection="w0", check="write")


def _readback(status: int, path: str = "/api/v1/projects/p1") -> Observation:
    return Observation("GET", path, status, connection="w0", check="readback")


def _obs(status: int, connection: str = "c") -> Observation:
    return Observation("POST", "/api/v1/x", status, connection=connection)


def test_registry_covers_the_pilot_oracles() -> None:
    assert {"O1", "O4", "O5"} <= set(ORACLES)


def test_o1_passes_when_the_dependent_request_succeeds() -> None:
    verdict = o1_created_row_is_visible([CREATE, Observation("POST", "/f", 201, "B")])
    assert verdict.ok, verdict.detail


def test_o1_flags_a_dependent_request_that_cannot_see_the_row() -> None:
    verdict = o1_created_row_is_visible([CREATE, Observation("POST", "/f", 500, "B")])
    assert not verdict.ok
    assert not verdict.env
    assert "500" in verdict.detail


def test_o1_treats_a_failed_create_as_environment() -> None:
    verdict = o1_created_row_is_visible([_obs(404), _obs(201)])
    assert not verdict.ok and verdict.env


def test_o4_accepts_exactly_one_winner_and_conflicts() -> None:
    verdict = ORACLES["O4"]([_obs(201), _obs(409), _obs(409)])
    assert verdict.ok, verdict.detail


def test_o4_flags_two_winners() -> None:
    verdict = ORACLES["O4"]([_obs(201), _obs(201), _obs(409)])
    assert not verdict.ok
    assert "2 winners" in verdict.detail


def test_o4_flags_a_server_error_instead_of_a_conflict() -> None:
    verdict = ORACLES["O4"]([_obs(201), _obs(500)])
    assert not verdict.ok
    assert "server error" in verdict.detail


def test_o5_accepts_one_claim_and_conflicts() -> None:
    """TASK-0220 D3: the claim contract knows 201/404/409/422 — 409 is the loser."""
    verdict = ORACLES["O5"]([_obs(201), _obs(409), _obs(409)])
    assert verdict.ok, verdict.detail


def test_o5_rejects_a_forbidden_loser() -> None:
    """A 403 in the race is a broken authorization, not a conflict (D3).

    Accepting 403 here would let "the second claimant was never allowed in"
    masquerade as a correct single-owner outcome.
    """
    verdict = ORACLES["O5"]([_obs(201), _obs(403), _obs(409)])
    assert not verdict.ok
    assert not verdict.env
    assert "403" in verdict.detail


def test_o5_flags_two_successful_claims() -> None:
    verdict = ORACLES["O5"]([_obs(200), _obs(201), _obs(409)])
    assert not verdict.ok
    assert "2 winners" in verdict.detail


def test_exactly_one_winner_needs_at_least_two_observations() -> None:
    verdict = ORACLES["O5"]([_obs(200)])
    assert not verdict.ok and verdict.env


# ── O6: a 2xx must be readable on the next request (TASK-0298) ──


def test_o6_passes_when_a_successful_write_is_readable() -> None:
    verdict = o6_success_then_visible([WRITE, _readback(200)])
    assert verdict.ok, verdict.detail


def test_o6_flags_a_success_that_was_not_persisted() -> None:
    verdict = o6_success_then_visible([WRITE, _readback(404)])
    assert not verdict.ok
    assert not verdict.env
    assert "404" in verdict.detail and "not persisted" in verdict.detail


def test_o6_flags_a_write_that_did_not_succeed() -> None:
    failed = Observation("POST", "/api/v1/projects", 500, connection="w0", check="write")
    verdict = o6_success_then_visible([failed])
    assert not verdict.ok
    assert "500" in verdict.detail


def test_o6_treats_a_failed_readback_as_a_violation() -> None:
    verdict = o6_success_then_visible([WRITE, _readback(500)])
    assert not verdict.ok
    assert "500" in verdict.detail


def test_o6_needs_a_tagged_write_and_a_readback() -> None:
    assert o6_success_then_visible([Observation("POST", "/p", 201)]).env
    assert o6_success_then_visible([WRITE]).env


# ── O2: every accepted PATCH must survive the next read (TASK-0273) ──

ROW = "/api/v1/projects/p1"


def _patch(field: str, value: str, status: int = 200) -> Observation:
    return Observation(
        "PATCH",
        ROW,
        status,
        connection=f"w-{field}",
        check="write",
        payload=json.dumps({field: value}),
    )


def _state(status: int = 200, **fields: str) -> Observation:
    return Observation(
        "GET", ROW, status, connection="readback", check="readback", payload=json.dumps(fields)
    )


def test_o2_passes_when_every_accepted_field_is_visible() -> None:
    verdict = o2_accepted_changes_are_visible(
        [
            _patch("name", "n1"),
            _patch("description", "d1"),
            _state(name="n1", description="d1"),
        ]
    )
    assert verdict.ok, verdict.detail


def test_o2_names_the_lost_field() -> None:
    verdict = o2_accepted_changes_are_visible(
        [
            _patch("name", "n1"),
            _patch("description", "d1"),
            _state(name="n1", description="old"),
        ]
    )
    assert not verdict.ok
    assert not verdict.env
    assert "description" in verdict.detail
    assert "lost" in verdict.detail


def test_o2_rejects_a_write_that_was_not_accepted() -> None:
    verdict = o2_accepted_changes_are_visible([_patch("name", "n1", status=500), _state(name="n1")])
    assert not verdict.ok
    assert not verdict.env
    assert "500" in verdict.detail


def test_o2_a_row_that_vanished_after_accepted_changes_is_a_violation() -> None:
    verdict = o2_accepted_changes_are_visible([_patch("name", "n1"), _state(404)])
    assert not verdict.ok
    assert not verdict.env
    assert "404" in verdict.detail


def test_o2_without_a_readback_is_environment() -> None:
    assert o2_accepted_changes_are_visible([_patch("name", "n1")]).env
    assert o2_accepted_changes_are_visible([_state(name="n1")]).env
    assert o2_accepted_changes_are_visible([]).env


def test_o2_refuses_to_guess_without_a_parsable_payload() -> None:
    untagged = Observation("PATCH", ROW, 200, check="write")
    garbage = Observation("PATCH", ROW, 200, check="write", payload="{not json")
    assert o2_accepted_changes_are_visible([untagged, _state(name="n1")]).env
    assert o2_accepted_changes_are_visible([garbage, _state(name="n1")]).env


# ── O3: mutually exclusive transitions must not both land (TASK-0274) ──

TASK = "/api/v1/tasks/t1"


def _claim(status: int = 201) -> Observation:
    return Observation(
        "POST",
        f"{TASK}/claim",
        status,
        connection="claim",
        check="write",
        payload=json.dumps({"claim": True}),
    )


def _cancel(status: int = 200) -> Observation:
    return Observation(
        "PATCH",
        TASK,
        status,
        connection="cancel",
        check="write",
        payload=json.dumps({"status": "cancelled"}),
    )


def _task(status: str, code: int = 200) -> Observation:
    return Observation(
        "GET",
        TASK,
        code,
        connection="readback",
        check="readback",
        payload=json.dumps({"status": status}),
    )


def _claims(states: list[str], code: int = 200) -> Observation:
    items = [{"id": f"c{i}", "state": state} for i, state in enumerate(states)]
    return Observation(
        "GET",
        f"{TASK}/claims",
        code,
        connection="readback",
        check="readback",
        payload=json.dumps({"items": items}),
    )


def test_o3_passes_when_the_winner_and_the_claims_agree() -> None:
    verdict = o3_mutually_exclusive_transitions(
        [_claim(201), _cancel(409), _task("claimed"), _claims(["active"])]
    )
    assert verdict.ok, verdict.detail


def test_o3_flags_an_active_claim_on_a_cancelled_task() -> None:
    verdict = o3_mutually_exclusive_transitions(
        [_claim(201), _cancel(200), _task("cancelled"), _claims(["active"])]
    )
    assert not verdict.ok
    assert not verdict.env
    assert "cancelled" in verdict.detail and "active" in verdict.detail


def test_o3_flags_two_accepted_exclusive_targets() -> None:
    # The cancel was accepted and then silently overwritten by the claim: the
    # row looks consistent, but the state machine lost a transition it
    # acknowledged to the client.
    verdict = o3_mutually_exclusive_transitions(
        [_claim(201), _cancel(200), _task("claimed"), _claims(["active"])]
    )
    assert not verdict.ok
    assert "mutually exclusive" in verdict.detail


def test_o3_flags_a_claimed_task_without_a_claim() -> None:
    verdict = o3_mutually_exclusive_transitions(
        [_claim(201), _cancel(409), _task("claimed"), _claims([])]
    )
    assert not verdict.ok
    assert "active claim" in verdict.detail


def test_o3_without_readbacks_is_environment() -> None:
    assert o3_mutually_exclusive_transitions([_claim(201), _cancel(409)]).env
    assert o3_mutually_exclusive_transitions([_task("claimed"), _claims(["active"])]).env


def test_o3_refuses_to_guess_without_a_parsable_payload() -> None:
    garbage = Observation("GET", TASK, 200, check="readback", payload="{not json")
    assert o3_mutually_exclusive_transitions([_claim(201), garbage, _claims(["active"])]).env


# ── O7: mutually exclusive status targets (TASK-0342, class T8) ──


def _complete(status: int = 200) -> Observation:
    return Observation(
        "POST",
        f"{TASK}/complete",
        status,
        connection="complete",
        check="write",
        payload=json.dumps({"status": "done"}),
    )


def test_o7_passes_when_only_one_exclusive_target_is_accepted() -> None:
    verdict = o7_exclusive_targets_are_serialised(
        [_complete(200), _cancel(409), _task("done")]
    )
    assert verdict.ok, verdict.detail


def test_o7_flags_two_accepted_exclusive_targets() -> None:
    # `complete` writes the status unconditionally while the cancel goes
    # through the compare-and-set path: both can answer 2xx, and the loser's
    # effect is silently overwritten.
    verdict = o7_exclusive_targets_are_serialised(
        [_complete(200), _cancel(200), _task("done")]
    )
    assert not verdict.ok
    assert not verdict.env
    assert "both" in verdict.detail and "done" in verdict.detail


def test_o7_flags_an_accepted_target_that_is_not_visible() -> None:
    verdict = o7_exclusive_targets_are_serialised(
        [_complete(200), _cancel(409), _task("cancelled")]
    )
    assert not verdict.ok
    assert not verdict.env
    assert "done" in verdict.detail and "cancelled" in verdict.detail


def test_o7_passes_when_both_transitions_are_refused() -> None:
    verdict = o7_exclusive_targets_are_serialised(
        [_complete(409), _cancel(409), _task("in_progress")]
    )
    assert verdict.ok, verdict.detail


def test_o7_without_a_readback_is_environment() -> None:
    assert o7_exclusive_targets_are_serialised([_complete(200), _cancel(409)]).env


def test_o7_without_two_distinct_targets_is_environment() -> None:
    verdict = o7_exclusive_targets_are_serialised(
        [_complete(200), _complete(200), _task("done")]
    )
    assert verdict.env
    assert "two exclusive targets" in verdict.detail


def test_o7_refuses_to_guess_without_a_parsable_payload() -> None:
    garbage = Observation("PATCH", TASK, 200, check="write", payload="{not json")
    assert o7_exclusive_targets_are_serialised([garbage, _cancel(409), _task("done")]).env
