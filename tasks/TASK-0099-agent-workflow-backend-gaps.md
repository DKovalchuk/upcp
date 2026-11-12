# TASK-0099: Agent Workflow Backend Gaps

**Sprint:** M15 S17.1
**Milestone:** M15 (0.17.0)
**Spec:** SPEC-0018
**Status:** backlog (переписана 2026-11-12 после аудита TASK-0207 —
остался только B7)
**Story Points:** ~3 (из ~15)

## Shipped (evidence 2026-11-12)

- **B1 Clarifications** — `delivery/workflow.py`, `api/v1/task_workflow.py:311,354`;
  `test_clarification_service.py`, `test_clarification_api.py`.
- **B2 Stale reaper** — `delivery/stale_reaper.py:26,112`, `api/v1/reaper.py:20`,
  startup в `main.py:42`; `test_stale_reaper.py`.
- **B3 Inbox events** — `delivery/inbox_events.py:15`,
  `alembic/versions/0018_add_agent_inbox_events.py`; `test_inbox_events.py`.
- **B4 Lifecycle** — `delivery/lifecycle.py:5,22`,
  `delivery/service.py:140-142,171-179,218-225`; `test_lifecycle_enforcement.py`.
- **B5 Agent metrics** — `identity/agent_endpoints.py:110-160`.
- **B6 Agent detail endpoints** — claims/activity/evidence/reviews/
  clarifications (`agent_endpoints.py:310,346,371,396,421`);
  `test_agent_detail.py`.

Таргетный прогон: **86 passed** (включая все файлы выше).

## Remaining scope

### B7: Task Dependency CRUD

Роутов нет: `grep -rn dependencies backend/app/api/v1/*.py` находит только
FastAPI `dependencies=`. Есть утилита `delivery/dependencies.py:11`
(`detect_cycle`) и `tests/test_dependencies.py`.

- [ ] `POST /tasks/{id}/dependencies`
- [ ] `DELETE /tasks/{id}/dependencies/{dep_id}`
- [ ] `GET /tasks/{id}/dependencies`
- [ ] Cycle detection на создании (переиспользовать `detect_cycle`)
- [ ] Тесты: создание, удаление, список, негатив — цикл, дубль, чужая задача
- [ ] Права: `require_permission("update", "task")` на мутациях

## Acceptance Criteria

- [ ] B7 эндпоинты работают с существующей auth-моделью (web + agent).
- [ ] Цикл отклоняется 4xx с внятной ошибкой.
- [ ] Тесты B7 зелёные, coverage не падает.

## DoD

- [ ] Design `## Design` + approval (standard; API-контракт).
- [ ] AC с evidence.
- [ ] PROJECT_STATUS обновлён.
