"""Concurrency contention oracle — the invariant behind the `concurrency` profile.

SPEC-0035 / TASK-0232. A latency profile answers "how fast"; a contention
profile must answer "did the exclusive write hold". The Locust scenario records
one *contention group* per episode (N concurrent ``POST /tasks/{id}/claim`` on
one fresh ``ready`` task plus a post-state readback) as a JSON line; this module
judges those lines without touching a stack and without parsing logs.

Invariants (see ``tasks/TASK-0232-concurrency-oracle.md``):

- I1 exclusivity — exactly one 2xx per group (``one_winner``), at most one for
  ``at_most_one_winner``;
- I2 no 5xx under contention, ever;
- I3 every non-2xx is a documented refusal (409/403/422) — anything else
  (404/401/429/…) makes the group undecidable, never a bug;
- I4 post-state agrees with the winners (a 2xx without a persisted claim or an
  extra active claim is a defect).

Verdict values: ``clean`` (every decidable group is clean, ≥1 decidable),
``bug`` (any violation), ``env`` (nothing decidable). Exit code 3 only for
``bug`` — an undecidable run must never look like a defect.

Usage:
    python -m tests.performance.concurrency_oracle \
        --observations tests/performance/results/concurrency_observations.jsonl \
        --run-id 20261204_120000 --out-dir tests/performance/results
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = "upcp-concurrency-observations/v1"
VERDICT_SCHEMA = "upcp-concurrency-verdict/v1"
OBSERVATION_FILE = "concurrency_observations.jsonl"
VERDICT_FILE = "concurrency-verdict.json"
VERDICT_MARKDOWN = "concurrency-verdict.md"
OBSERVATION_ENV = "UPCP_CONCURRENCY_OBS"

REFUSAL_STATUSES = frozenset({403, 409, 422})
ONE_WINNER = "one_winner"
AT_MOST_ONE_WINNER = "at_most_one_winner"
MIN_GROUP_SIZE = 2
# Bounded artifact: a broken build can produce thousands of identical findings.
MAX_FINDINGS = 20


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def observations_path() -> Path:
    """Location of the structured journal (env override for CI sandboxes)."""
    override = os.environ.get(OBSERVATION_ENV)
    if override:
        return Path(override)
    return Path(__file__).parent / "results" / OBSERVATION_FILE


def append_observation(record: dict, path: Path | None = None) -> None:
    """Append one group record as a single JSON line."""
    target = path or observations_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def read_observations(
    path: Path | None = None, *, run_id: str | None = None
) -> tuple[list[dict], int]:
    """Read the journal; returns (records, malformed_line_count).

    A killed Locust run leaves a truncated last line — skipped and counted so
    the verdict can say "readable but incomplete" instead of crashing.
    """
    target = path or observations_path()
    if not target.exists():
        return [], 0
    records: list[dict] = []
    malformed = 0
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError:
            malformed += 1
            continue
        if not isinstance(item, dict) or "group" not in item or "attempts" not in item:
            malformed += 1
            continue
        if run_id is not None and item.get("run") != run_id:
            continue
        records.append(item)
    return records, malformed


def _status(attempt: dict) -> int:
    """Coerce a recorded status; an unreadable status becomes 0 (undecidable)."""
    if not isinstance(attempt, dict):
        return 0
    try:
        return int(attempt.get("status") or 0)
    except (TypeError, ValueError):
        return 0


def _count(value: object) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _is_win(status: int) -> bool:
    return 200 <= status < 300


def _is_server_error(status: int) -> bool:
    return 500 <= status < 600


def _finding(group: dict, rule: str, detail: str) -> dict:
    return {
        "group": str(group.get("group")),
        "target": group.get("target"),
        "rule": rule,
        "detail": detail,
    }


def _judge_group(group: dict, min_group_size: int) -> tuple[str, dict | None]:
    """Classify one group: clean | bug | inconclusive | skipped (+ finding)."""
    attempts = group.get("attempts") or []
    if not isinstance(attempts, list):
        return "skipped", None
    if len(attempts) < min_group_size:
        return "skipped", None

    statuses = [_status(attempt) for attempt in attempts]
    winners = [attempt for attempt in attempts if _is_win(_status(attempt))]

    # I2 first: an unhandled exception path is a defect whatever else happened.
    errors = [status for status in statuses if _is_server_error(status)]
    if errors:
        return "bug", _finding(
            group, "server_error", f"{len(errors)} 5xx under contention: {sorted(errors)}"
        )

    # I1: exclusivity (both expectations forbid two winners).
    if len(winners) > 1:
        return "bug", _finding(
            group,
            "two_winners",
            f"{len(winners)} successful claims on one resource: {statuses}",
        )

    # I3: a refusal we do not recognise is an environment/probe problem.
    unexpected = [
        status
        for status in statuses
        if not _is_win(status) and status not in REFUSAL_STATUSES and not _is_server_error(status)
    ]
    if unexpected:
        return "inconclusive", None

    expectation = group.get("expectation") or ONE_WINNER
    post_state = group.get("post_state") or None
    if isinstance(post_state, dict):
        active = _count(post_state.get("active_claims"))
        # I4: the persisted state must explain the observed winners.
        if len(winners) == 1 and active == 0:
            return "bug", _finding(
                group, "success_not_persisted", "201/200 returned but no active claim exists"
            )
        if active >= 2:
            return "bug", _finding(
                group, "phantom_claim", f"{active} active claims on a unique-claim resource"
            )
        if len(winners) == 1:
            winner_agent = winners[0].get("agent_id")
            holder = post_state.get("agent_id")
            if winner_agent and holder and holder != winner_agent:
                return "bug", _finding(
                    group,
                    "winner_mismatch",
                    f"winner {winner_agent} but the active claim belongs to {holder}",
                )
        return "clean", None

    # No post-state: I1/I2 are still decidable.
    if len(winners) == 1:
        return "clean", None
    if expectation == AT_MOST_ONE_WINNER and not winners:
        return "clean", None
    # 0 winners and no readback — the resource was already taken; nothing learned.
    return "inconclusive", None


def evaluate(
    observations: list[dict],
    *,
    run_id: str | None = None,
    min_group_size: int = MIN_GROUP_SIZE,
    malformed: int = 0,
) -> dict:
    """Judge contention groups and return the verdict document (pure)."""
    usable = [item for item in observations if run_id is None or item.get("run") == run_id]
    filtered = len(observations) - len(usable)

    # One record per group id; a re-recorded group keeps the newest record.
    groups: dict[str, dict] = {}
    for item in usable:
        groups[str(item["group"])] = item

    counts = {
        "total": len(groups),
        "clean": 0,
        "bug": 0,
        "inconclusive": 0,
        "skipped": 0,
        "decidable": 0,
    }
    findings: list[dict] = []
    for group_id in sorted(groups):
        outcome, finding = _judge_group(groups[group_id], min_group_size)
        counts[outcome] += 1
        if outcome in ("clean", "bug"):
            counts["decidable"] += 1
        if finding is not None:
            findings.append(finding)

    findings.sort(key=lambda item: (item["group"], item["rule"]))
    total_requests = sum(len(groups[group_id].get("attempts") or []) for group_id in groups)

    if not usable and malformed:
        verdict, reason = "env", "observations_unreadable"
    elif not usable:
        verdict, reason = "env", "no_observations"
    elif findings:
        verdict, reason = "bug", "contention_invariant_violated"
    elif counts["decidable"]:
        verdict, reason = "clean", "all_groups_clean"
    else:
        verdict, reason = "env", "no_decidable_group"

    return {
        "schema": VERDICT_SCHEMA,
        "generated_at": _now(),
        "verdict": verdict,
        "reason": reason,
        "groups": counts,
        "counts": {
            "records": len(usable),
            "filtered": filtered,
            "malformed": malformed,
            "requests": total_requests,
        },
        "findings": findings[:MAX_FINDINGS],
        "findings_total": len(findings),
    }


def exit_code(verdict: dict) -> int:
    """3 = a confirmed contention defect; undecidable runs never fail a job."""
    return 3 if verdict.get("verdict") == "bug" else 0


def render_markdown(verdict: dict) -> str:
    """Human-readable section for the perf report (advisory)."""
    groups = verdict["groups"]
    lines = [
        "## Concurrency Oracle (contention invariant)",
        "",
        f"**Verdict:** `{verdict['verdict']}` — {verdict['reason']}",
        "",
        "| Groups | Decidable | Clean | Bug | Inconclusive | Skipped | Requests |",
        "|--------|-----------|-------|-----|--------------|---------|----------|",
        f"| {groups['total']} | {groups['decidable']} | {groups['clean']} "
        f"| {groups['bug']} | {groups['inconclusive']} | {groups['skipped']} "
        f"| {verdict['counts']['requests']} |",
    ]
    findings = verdict.get("findings") or []
    if findings:
        lines.extend(
            [
                "",
                f"**Findings:** {verdict.get('findings_total', len(findings))}"
                f" (first {len(findings)} shown)",
                "",
                "| Group | Target | Rule | Detail |",
                "|-------|--------|------|--------|",
            ]
        )
        for finding in findings:
            lines.append(
                f"| {finding['group']} | {finding['target'] or '—'} "
                f"| {finding['rule']} | {finding['detail']} |"
            )
    return "\n".join(lines) + "\n"


def write_verdict(verdict: dict, out_dir: Path | str) -> Path:
    """Write ``concurrency-verdict.json`` + ``.md``; returns the JSON path."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / VERDICT_FILE
    json_path.write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    (directory / VERDICT_MARKDOWN).write_text(render_markdown(verdict), encoding="utf-8")
    return json_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UPCP concurrency contention oracle (SPEC-0035)")
    parser.add_argument("--observations", default=None, help="journal path (default: results/)")
    parser.add_argument("--run-id", default=None, help="only judge records of this run")
    parser.add_argument("--out-dir", default=None, help="where to write the verdict artifacts")
    parser.add_argument("--min-group-size", type=int, default=MIN_GROUP_SIZE)
    args = parser.parse_args(argv)

    path = Path(args.observations) if args.observations else observations_path()
    records, malformed = read_observations(path, run_id=args.run_id)
    verdict = evaluate(
        records, run_id=args.run_id, min_group_size=args.min_group_size, malformed=malformed
    )
    if args.out_dir:
        write_verdict(verdict, args.out_dir)
    print(
        f"event=perf_concurrency_oracle verdict={verdict['verdict']} "
        f"reason={verdict['reason']} groups={verdict['groups']['total']} "
        f"decidable={verdict['groups']['decidable']} "
        f"findings={verdict['findings_total']}"
    )
    return exit_code(verdict)


if __name__ == "__main__":
    sys.exit(main())
