"""Every mutating handler must commit before the response (TASK-0211).

`get_session` commits in the yield-teardown, i.e. after the response is sent,
so a client that immediately queries a dependent resource can hit the FK
window that produced the 500 in gate #661. The contract is explicit: a
handler decorated with `@router.post|patch|put|delete` calls `commit(` in its
own body.

`EXEMPT` is the shrinking debt list: an entry may only disappear. A new
handler without `commit(` fails; a migrated handler left in `EXEMPT` fails as
stale; the list may not grow past its baseline.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
API_DIR = REPO_ROOT / "backend" / "app" / "api" / "v1"

# Baseline measured 2026-12-04: 59 mutating handlers, 54 on teardown-commit.
BASELINE = 54

EXEMPT: dict[tuple[str, str], str] = {
    ("delivery.py", "update_feature"): "stage 3 — teardown-commit, contract pending",
    ("delivery.py", "delete_feature"): "stage 3 — teardown-commit, contract pending",
    ("delivery.py", "bulk_update_tasks"): "stage 3 — teardown-commit, contract pending",
    ("delivery.py", "update_task"): "stage 3 — teardown-commit, contract pending",
    ("delivery.py", "move_task"): "stage 3 — teardown-commit, contract pending",
    ("delivery.py", "delete_task"): "stage 3 — teardown-commit, contract pending",
    ("delivery.py", "create_subtask"): "stage 3 — teardown-commit, contract pending",
    ("delivery.py", "update_subtask"): "stage 3 — teardown-commit, contract pending",
    ("delivery.py", "delete_subtask"): "stage 3 — teardown-commit, contract pending",
    ("delivery.py", "create_comment"): "stage 3 — teardown-commit, contract pending",
    ("gitread.py", "create_provider"): "stage 6 — teardown-commit, contract pending",
    ("gitread.py", "delete_provider"): "stage 6 — teardown-commit, contract pending",
    ("gitread.py", "update_provider"): "stage 6 — teardown-commit, contract pending",
    ("gitread.py", "create_link"): "stage 6 — teardown-commit, contract pending",
    ("gitread.py", "delete_link"): "stage 6 — teardown-commit, contract pending",
    ("notification_channels.py", "create_channel"): "stage 5 — teardown-commit, contract pending",
    ("notification_channels.py", "update_channel"): "stage 5 — teardown-commit, contract pending",
    ("notification_channels.py", "delete_channel"): "stage 5 — teardown-commit, contract pending",
    ("notification_channels.py", "toggle_channel"): "stage 5 — teardown-commit, contract pending",
    ("notification_channels.py", "test_channel"): "stage 5 — teardown-commit, contract pending",
    ("notifications.py", "mark_notification_read"): "stage 5 — teardown-commit, contract pending",
    ("notifications.py", "mark_all_read"): "stage 5 — teardown-commit, contract pending",
    ("projects.py", "update_project"): "stage 2 — teardown-commit, contract pending",
    ("projects.py", "delete_project"): "stage 2 — teardown-commit, contract pending",
    ("quality.py", "create_ac"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "update_ac"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "delete_ac"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "create_dod"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "update_dod"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "delete_dod"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "complete_task"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "submit_task_for_review"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "create_evidence"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "agent_verify_evidence"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "human_accept_evidence"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "reject_evidence"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "upload_evidence_file"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "create_review_round"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "start_review_round"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "create_review_finding"): "stage 4 — teardown-commit, contract pending",
    ("quality.py", "submit_verdict"): "stage 4 — teardown-commit, contract pending",
    ("reaper.py", "reaper_tick_endpoint"): "stage 6 — teardown-commit, contract pending",
    ("reporting.py", "generate_daily_report"): "stage 6 — teardown-commit, contract pending",
    ("reporting.py", "summarize_report"): "stage 6 — teardown-commit, contract pending",
    ("structure.py", "update_component"): "stage 2 — teardown-commit, contract pending",
    ("structure.py", "delete_component"): "stage 2 — teardown-commit, contract pending",
    ("structure.py", "update_module"): "stage 2 — teardown-commit, contract pending",
    ("structure.py", "delete_module"): "stage 2 — teardown-commit, contract pending",
    ("task_workflow.py", "claim_task"): "stage 5 — teardown-commit, contract pending",
    ("task_workflow.py", "release_task"): "stage 5 — teardown-commit, contract pending",
    ("task_workflow.py", "heartbeat_task"): "stage 5 — teardown-commit, contract pending",
    ("task_workflow.py", "progress_task"): "stage 5 — teardown-commit, contract pending",
    ("task_workflow.py", "create_clarification"): "stage 5 — teardown-commit, contract pending",
    ("task_workflow.py", "answer_clarification"): "stage 5 — teardown-commit, contract pending",
}


def _mutating_handlers() -> list[tuple[str, str, str, bool]]:
    rows: list[tuple[str, str, str, bool]] = []
    for path in sorted(API_DIR.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call) or not isinstance(
                    decorator.func, ast.Attribute
                ):
                    continue
                if decorator.func.attr not in {"post", "patch", "put", "delete"}:
                    continue
                body = ast.get_source_segment(source, node) or ""
                rows.append((path.name, node.name, decorator.func.attr.upper(), "commit(" in body))
    return rows


def test_every_mutating_handler_commits_before_the_response() -> None:
    offenders = [
        f"{name}:{func} {method}"
        for name, func, method, commits in _mutating_handlers()
        if not commits and (name, func) not in EXEMPT
    ]
    assert not offenders, (
        "mutating handlers without commit() before the response "
        f"(add the commit, or justify an EXEMPT entry): {offenders}"
    )


def test_the_exempt_list_only_shrinks() -> None:
    assert len(EXEMPT) <= BASELINE, "EXEMPT grew: the contract is not being paid down"
    stale = [
        f"{name}:{func} ({reason})"
        for (name, func), reason in EXEMPT.items()
        if next(
            (commits for n, f, _m, commits in _mutating_handlers() if (n, f) == (name, func)),
            None,
        )
        is not False
    ]
    assert not stale, f"EXEMPT entries no longer needed — remove them: {stale}"
