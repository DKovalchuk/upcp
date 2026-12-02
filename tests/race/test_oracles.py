"""Unit tests for the contour oracles (SPEC-0036, TASK-0219).

Oracles decide verdicts by code (D6), so they are the cheapest place to pin
the contract: exactly-one-winner semantics, server errors are not conflicts,
and a broken stand is `env`, never a product bug.
"""

from __future__ import annotations

import sys
from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parents[1]
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))
REPO_ROOT = Path(__file__).resolve().parents[2]

from race.oracles import ORACLES, Observation, o1_created_row_is_visible  # noqa: E402

CREATE = Observation("POST", "/api/v1/projects", 201, connection="A")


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
