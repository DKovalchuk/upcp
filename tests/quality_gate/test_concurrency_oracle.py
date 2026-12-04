"""Tests for the concurrency contention oracle (SPEC-0035 / TASK-0232).

RED PHASE: `tests.performance.concurrency_oracle` does not exist yet — every
test here fails at import until the module lands. They are the contract:

- I1 exclusivity: exactly one 2xx per contention group (``one_winner``),
  at most one for ``at_most_one_winner``;
- I2 no 5xx under contention, ever;
- I3 non-2xx must be a documented refusal (409/403/422) — anything else is an
  environment problem, not a defect;
- I4 post-state agrees with the number of successes;
- verdict values ``clean`` / ``bug`` / ``env`` and exit code 3 only for ``bug``.

The oracle is a pure function over records written by the Locust scenario —
no stack, no log parsing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.performance import concurrency_oracle as O  # noqa: E402

SCENARIO = REPO_ROOT / "tests" / "performance" / "locustfiles" / "scenario_concurrency.py"
RUNNER = REPO_ROOT / "tests" / "performance" / "runner.py"
RUN = "20261204_120000"


def rec(
    group: str,
    statuses: list[int],
    *,
    expectation: str = "one_winner",
    post_state: dict | None = None,
    run: str = RUN,
    target: str = "task_claim",
    agents: list[str] | None = None,
) -> dict:
    """Build one observation record exactly as the scenario writes it."""
    agent_ids = agents or ["agent-a"] * len(statuses)
    return {
        "schema": O.SCHEMA,
        "run": run,
        "group": group,
        "target": target,
        "expectation": expectation,
        "attempts": [
            {"status": status, "agent_id": agent}
            for status, agent in zip(statuses, agent_ids, strict=True)
        ],
        "post_state": post_state,
    }


# ── I1: exactly one winner (positive) ─────────────────────────────────


def test_single_winner_with_documented_conflicts_is_clean():
    verdict = O.evaluate(
        [rec("g1", [201, 409, 409, 409], post_state={"active_claims": 1, "agent_id": "agent-a"})],
        run_id=RUN,
    )
    assert verdict["verdict"] == "clean"
    assert verdict["reason"] == "all_groups_clean"
    assert verdict["groups"]["decidable"] == 1
    assert verdict["findings"] == []


# ── I1: two winners = bug (negative) ──────────────────────────────────


def test_two_winners_is_a_bug():
    verdict = O.evaluate([rec("g1", [201, 201, 409])], run_id=RUN)
    assert verdict["verdict"] == "bug"
    assert verdict["reason"] == "contention_invariant_violated"
    assert [f["rule"] for f in verdict["findings"]] == ["two_winners"]
    assert verdict["groups"]["bug"] == 1


# ── I2: 5xx is always a bug (negative) ────────────────────────────────


def test_server_error_in_group_is_a_bug():
    verdict = O.evaluate([rec("g1", [201, 500, 409])], run_id=RUN)
    assert verdict["verdict"] == "bug"
    assert [f["rule"] for f in verdict["findings"]] == ["server_error"]


# ── boundary: no data, no decisions ───────────────────────────────────


def test_no_observations_is_env():
    verdict = O.evaluate([], run_id=RUN)
    assert verdict["verdict"] == "env"
    assert verdict["reason"] == "no_observations"
    assert verdict["groups"]["total"] == 0


def test_every_group_refused_without_post_state_is_env():
    """All 409 and nothing to compare — the probe learned nothing."""
    verdict = O.evaluate([rec("g1", [409, 409]), rec("g2", [409, 409])], run_id=RUN)
    assert verdict["verdict"] == "env"
    assert verdict["reason"] == "no_decidable_group"
    assert verdict["groups"]["inconclusive"] == 2


def test_at_most_one_winner_with_zero_wins_is_clean():
    verdict = O.evaluate(
        [rec("g1", [409, 409], expectation="at_most_one_winner", post_state={"active_claims": 1})],
        run_id=RUN,
    )
    assert verdict["verdict"] == "clean"


def test_single_request_group_is_skipped():
    """One request cannot contend with itself."""
    verdict = O.evaluate([rec("g1", [201]), rec("g2", [201])], run_id=RUN)
    assert verdict["groups"]["skipped"] == 2
    assert verdict["verdict"] == "env"
    assert verdict["reason"] == "no_decidable_group"


# ── I4: post-state must agree with the successes ──────────────────────


def test_success_without_persisted_claim_is_a_bug():
    verdict = O.evaluate([rec("g1", [201, 409], post_state={"active_claims": 0})], run_id=RUN)
    assert verdict["verdict"] == "bug"
    assert [f["rule"] for f in verdict["findings"]] == ["success_not_persisted"]


def test_more_active_claims_than_winners_is_a_bug():
    verdict = O.evaluate([rec("g1", [201, 409], post_state={"active_claims": 2})], run_id=RUN)
    assert verdict["verdict"] == "bug"
    assert [f["rule"] for f in verdict["findings"]] == ["phantom_claim"]


def test_post_state_agent_must_match_the_winner():
    ok = O.evaluate(
        [rec("g1", [201, 409], post_state={"active_claims": 1, "agent_id": "agent-a"})],
        run_id=RUN,
    )
    assert ok["verdict"] == "clean"

    mismatch = O.evaluate(
        [rec("g1", [201, 409], post_state={"active_claims": 1, "agent_id": "agent-b"})],
        run_id=RUN,
    )
    assert mismatch["verdict"] == "bug"
    assert [f["rule"] for f in mismatch["findings"]] == ["winner_mismatch"]


# ── I3: environment problems never become a bug ───────────────────────


def test_unexpected_status_makes_the_group_undecidable_not_a_bug():
    verdict = O.evaluate([rec("g1", [201, 429])], run_id=RUN)
    assert verdict["verdict"] == "env"
    assert verdict["groups"]["inconclusive"] == 1
    assert verdict["findings"] == []


# ── run isolation and malformed input ─────────────────────────────────


def test_records_from_another_run_are_ignored(tmp_path, monkeypatch):
    path = tmp_path / O.OBSERVATION_FILE
    monkeypatch.setenv("UPCP_CONCURRENCY_OBS", str(path))
    O.append_observation(rec("g-old", [201, 201], run="previous"))
    O.append_observation(rec("g-new", [201, 409], post_state={"active_claims": 1}))

    records, malformed = O.read_observations(path=path)
    assert len(records) == 2
    verdict = O.evaluate(records, run_id=RUN, malformed=malformed)
    assert malformed == 0
    assert verdict["verdict"] == "clean"
    assert verdict["counts"]["filtered"] == 1


def test_malformed_lines_are_counted_and_never_bug(tmp_path):
    missing, malformed = O.read_observations(path=tmp_path / O.OBSERVATION_FILE)
    assert missing == [] and malformed == 0

    path = tmp_path / O.OBSERVATION_FILE
    path.write_text('{"group": "g1", "attempts": [{"status": 201}]}\nnot json\n', encoding="utf-8")
    records, malformed = O.read_observations(path=path)
    assert len(records) == 1 and malformed == 1

    verdict = O.evaluate([], run_id=RUN, malformed=3)
    assert verdict["verdict"] == "env"
    assert verdict["reason"] == "observations_unreadable"
    assert verdict["counts"]["malformed"] == 3


# ── reporting contract ────────────────────────────────────────────────


def test_exit_code_is_three_only_for_bug():
    assert O.exit_code({"verdict": "bug"}) == 3
    assert O.exit_code({"verdict": "clean"}) == 0
    assert O.exit_code({"verdict": "env"}) == 0


def test_markdown_and_json_artifacts(tmp_path):
    verdict = O.evaluate([rec("g1", [201, 201])], run_id=RUN)
    text = O.render_markdown(verdict)
    assert "Concurrency Oracle" in text
    assert "bug" in text
    assert "two_winners" in text

    path = O.write_verdict(verdict, tmp_path)
    payload = json.loads(path.read_text())
    assert path.name == O.VERDICT_FILE
    assert payload["schema"] == O.VERDICT_SCHEMA
    assert payload["verdict"] == "bug"
    assert (tmp_path / "concurrency-verdict.md").exists()


def test_verdict_is_deterministic():
    records = [rec("g2", [201, 201]), rec("g1", [201, 500]), rec("g3", [201, 409])]
    first = O.evaluate(records, run_id=RUN)
    second = O.evaluate(list(reversed(records)), run_id=RUN)
    assert [f["group"] for f in first["findings"]] == ["g1", "g2"]
    for verdict in (first, second):
        verdict.pop("generated_at")
    assert first == second


# ── wiring contracts (text-level guard rails) ─────────────────────────


def test_scenario_emits_contention_groups():
    text = SCENARIO.read_text(encoding="utf-8")
    assert "concurrency_oracle" in text
    assert "append_observation" in text
    assert "contended_claim_group" in text
    assert '"expectation"' in text or "'expectation'" in text
    assert "post_state" in text


def test_runner_runs_the_oracle_for_the_concurrency_profile():
    text = RUNNER.read_text(encoding="utf-8")
    assert "concurrency_oracle" in text
    assert '"concurrency"' in text
    assert "UPCP_PERF_RUN_ID" in text
    assert "exit_code" in text
