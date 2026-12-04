# Commit before the response — handler inventory

Contract (TASK-0211): a handler decorated with `@router.post|patch|put|delete`
calls `commit(` in its own body, so the row is durable before the response
leaves. `get_session` commits in the yield-teardown, i.e. after the response.

Measured 2026-12-04: **59** mutating handlers, **59**
with an explicit commit; **0** remain on teardown-commit.

Debt paid: `EXEMPT` in the guard is now empty and `BASELINE` is 0, so the
contract is absolute — a new handler without `commit(` fails immediately.

| File | Handler | Method | Commit |
|---|---|---|---|
| `delivery.py` | `create_feature` | POST | explicit |
| `delivery.py` | `update_feature` | PATCH | explicit |
| `delivery.py` | `delete_feature` | DELETE | explicit |
| `delivery.py` | `create_task` | POST | explicit |
| `delivery.py` | `bulk_update_tasks` | PATCH | explicit |
| `delivery.py` | `update_task` | PATCH | explicit |
| `delivery.py` | `move_task` | POST | explicit |
| `delivery.py` | `delete_task` | DELETE | explicit |
| `delivery.py` | `create_subtask` | POST | explicit |
| `delivery.py` | `update_subtask` | PATCH | explicit |
| `delivery.py` | `delete_subtask` | DELETE | explicit |
| `delivery.py` | `create_comment` | POST | explicit |
| `gitread.py` | `create_provider` | POST | explicit |
| `gitread.py` | `delete_provider` | DELETE | explicit |
| `gitread.py` | `update_provider` | PATCH | explicit |
| `gitread.py` | `create_link` | POST | explicit |
| `gitread.py` | `delete_link` | DELETE | explicit |
| `notification_channels.py` | `create_channel` | POST | explicit |
| `notification_channels.py` | `update_channel` | PATCH | explicit |
| `notification_channels.py` | `delete_channel` | DELETE | explicit |
| `notification_channels.py` | `toggle_channel` | POST | explicit |
| `notification_channels.py` | `test_channel` | POST | explicit |
| `notifications.py` | `mark_notification_read` | POST | explicit |
| `notifications.py` | `mark_all_read` | POST | explicit |
| `projects.py` | `create_project` | POST | explicit |
| `projects.py` | `update_project` | PATCH | explicit |
| `projects.py` | `delete_project` | DELETE | explicit |
| `quality.py` | `create_ac` | POST | explicit |
| `quality.py` | `update_ac` | PATCH | explicit |
| `quality.py` | `delete_ac` | DELETE | explicit |
| `quality.py` | `create_dod` | POST | explicit |
| `quality.py` | `update_dod` | PATCH | explicit |
| `quality.py` | `delete_dod` | DELETE | explicit |
| `quality.py` | `complete_task` | POST | explicit |
| `quality.py` | `submit_task_for_review` | POST | explicit |
| `quality.py` | `create_evidence` | POST | explicit |
| `quality.py` | `agent_verify_evidence` | POST | explicit |
| `quality.py` | `human_accept_evidence` | POST | explicit |
| `quality.py` | `reject_evidence` | POST | explicit |
| `quality.py` | `upload_evidence_file` | POST | explicit |
| `quality.py` | `create_review_round` | POST | explicit |
| `quality.py` | `start_review_round` | POST | explicit |
| `quality.py` | `create_review_finding` | POST | explicit |
| `quality.py` | `submit_verdict` | POST | explicit |
| `reaper.py` | `reaper_tick_endpoint` | POST | explicit |
| `reporting.py` | `generate_daily_report` | POST | explicit |
| `reporting.py` | `summarize_report` | POST | explicit |
| `structure.py` | `create_component` | POST | explicit |
| `structure.py` | `update_component` | PATCH | explicit |
| `structure.py` | `delete_component` | DELETE | explicit |
| `structure.py` | `create_module` | POST | explicit |
| `structure.py` | `update_module` | PATCH | explicit |
| `structure.py` | `delete_module` | DELETE | explicit |
| `task_workflow.py` | `claim_task` | POST | explicit |
| `task_workflow.py` | `release_task` | POST | explicit |
| `task_workflow.py` | `heartbeat_task` | POST | explicit |
| `task_workflow.py` | `progress_task` | POST | explicit |
| `task_workflow.py` | `create_clarification` | POST | explicit |
| `task_workflow.py` | `answer_clarification` | POST | explicit |
