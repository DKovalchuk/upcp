# Commit before the response — handler inventory

Contract (TASK-0211): a handler decorated with `@router.post|patch|put|delete`
calls `commit(` in its own body, so the row is durable before the response
leaves. `get_session` commits in the yield-teardown, i.e. after the response.

Measured 2026-12-04: **59** mutating handlers, **5**
with an explicit commit, **54** on teardown-commit (the `EXEMPT` list).

The guard is `backend/tests/test_commit_before_response.py`: a new handler
without `commit(` fails, a migrated handler left in `EXEMPT` fails as stale,
and the list may not grow past its baseline.

| File | Handler | Method | Commit | Stage |
|---|---|---|---|---|
| `delivery.py` | `create_feature` | POST | explicit | — |
| `delivery.py` | `update_feature` | PATCH | teardown | stage 3 |
| `delivery.py` | `delete_feature` | DELETE | teardown | stage 3 |
| `delivery.py` | `create_task` | POST | explicit | — |
| `delivery.py` | `bulk_update_tasks` | PATCH | teardown | stage 3 |
| `delivery.py` | `update_task` | PATCH | teardown | stage 3 |
| `delivery.py` | `move_task` | POST | teardown | stage 3 |
| `delivery.py` | `delete_task` | DELETE | teardown | stage 3 |
| `delivery.py` | `create_subtask` | POST | teardown | stage 3 |
| `delivery.py` | `update_subtask` | PATCH | teardown | stage 3 |
| `delivery.py` | `delete_subtask` | DELETE | teardown | stage 3 |
| `delivery.py` | `create_comment` | POST | teardown | stage 3 |
| `gitread.py` | `create_provider` | POST | teardown | stage 6 |
| `gitread.py` | `delete_provider` | DELETE | teardown | stage 6 |
| `gitread.py` | `update_provider` | PATCH | teardown | stage 6 |
| `gitread.py` | `create_link` | POST | teardown | stage 6 |
| `gitread.py` | `delete_link` | DELETE | teardown | stage 6 |
| `notification_channels.py` | `create_channel` | POST | teardown | stage 5 |
| `notification_channels.py` | `update_channel` | PATCH | teardown | stage 5 |
| `notification_channels.py` | `delete_channel` | DELETE | teardown | stage 5 |
| `notification_channels.py` | `toggle_channel` | POST | teardown | stage 5 |
| `notification_channels.py` | `test_channel` | POST | teardown | stage 5 |
| `notifications.py` | `mark_notification_read` | POST | teardown | stage 5 |
| `notifications.py` | `mark_all_read` | POST | teardown | stage 5 |
| `projects.py` | `create_project` | POST | explicit | — |
| `projects.py` | `update_project` | PATCH | teardown | stage 2 |
| `projects.py` | `delete_project` | DELETE | teardown | stage 2 |
| `quality.py` | `create_ac` | POST | teardown | stage 4 |
| `quality.py` | `update_ac` | PATCH | teardown | stage 4 |
| `quality.py` | `delete_ac` | DELETE | teardown | stage 4 |
| `quality.py` | `create_dod` | POST | teardown | stage 4 |
| `quality.py` | `update_dod` | PATCH | teardown | stage 4 |
| `quality.py` | `delete_dod` | DELETE | teardown | stage 4 |
| `quality.py` | `complete_task` | POST | teardown | stage 4 |
| `quality.py` | `submit_task_for_review` | POST | teardown | stage 4 |
| `quality.py` | `create_evidence` | POST | teardown | stage 4 |
| `quality.py` | `agent_verify_evidence` | POST | teardown | stage 4 |
| `quality.py` | `human_accept_evidence` | POST | teardown | stage 4 |
| `quality.py` | `reject_evidence` | POST | teardown | stage 4 |
| `quality.py` | `upload_evidence_file` | POST | teardown | stage 4 |
| `quality.py` | `create_review_round` | POST | teardown | stage 4 |
| `quality.py` | `start_review_round` | POST | teardown | stage 4 |
| `quality.py` | `create_review_finding` | POST | teardown | stage 4 |
| `quality.py` | `submit_verdict` | POST | teardown | stage 4 |
| `reaper.py` | `reaper_tick_endpoint` | POST | teardown | stage 6 |
| `reporting.py` | `generate_daily_report` | POST | teardown | stage 6 |
| `reporting.py` | `summarize_report` | POST | teardown | stage 6 |
| `structure.py` | `create_component` | POST | explicit | — |
| `structure.py` | `update_component` | PATCH | teardown | stage 2 |
| `structure.py` | `delete_component` | DELETE | teardown | stage 2 |
| `structure.py` | `create_module` | POST | explicit | — |
| `structure.py` | `update_module` | PATCH | teardown | stage 2 |
| `structure.py` | `delete_module` | DELETE | teardown | stage 2 |
| `task_workflow.py` | `claim_task` | POST | teardown | stage 5 |
| `task_workflow.py` | `release_task` | POST | teardown | stage 5 |
| `task_workflow.py` | `heartbeat_task` | POST | teardown | stage 5 |
| `task_workflow.py` | `progress_task` | POST | teardown | stage 5 |
| `task_workflow.py` | `create_clarification` | POST | teardown | stage 5 |
| `task_workflow.py` | `answer_clarification` | POST | teardown | stage 5 |

Stages: 2 `projects/structure`, 3 `delivery`, 4 `quality`,
5 `task_workflow/notifications`, 6 `reporting/gitread/reaper`.
