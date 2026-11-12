# TASK-0098: M15 — Production Ready

**Sprint:** M15 (5 sprints: S17.1–S17.5)
**Milestone:** M15 (0.17.0)
**Story Points:** ~60
**Status:** DONE 2026-11-12 как umbrella-трекер (M15 4/4 DONE в
`ROADMAP_UNIFIED.md`); реальные остатки 7.7/9.4 вынесены в TASK-0208
**Spec:** SPEC-0017 (renamed from SPEC-0015 to avoid ID conflict)

> **NOTE**: Backend for M9–M11 is ALREADY IMPLEMENTED. This task focuses on:
> - Frontend UI for agent workflow, evidence, review
> - E2E test coverage
> - Observability instrumentation
> - Production hardening (graceful shutdown, etc.)

## Sprint Plan

### S17.1: Agent Workflow Core (2 weeks, ~15 pts)
- [ ] 7.1 Implement task claim endpoint (POST /tasks/{id}/claim)
- [ ] 7.2 Implement heartbeat endpoint (POST /tasks/{id}/heartbeat)
- [ ] 7.3 Implement stale claim detection (background job)
- [ ] 7.4 Add auth to agent endpoints (X-Agent-Token)

### S17.2: Clarification & Context (2 weeks, ~12 pts)
- [ ] 7.5 Implement clarification request (POST /tasks/{id}/clarifications)
- [ ] 7.6 Implement clarification answer (POST /clarifications/{id}/answer)
- [ ] 7.7 Implement context pack generator (GET /tasks/{id}/context-pack)

### S17.3: Evidence & DoD (2 weeks, ~14 pts)
- [ ] 8.1 Implement evidence attachment (POST /tasks/{id}/evidence)
- [ ] 8.2 Implement evidence verification (agent/human flow)
- [ ] 8.3 Implement DoD item management (CRUD)
- [ ] 8.4 Implement coverage calculation (GET /tasks/{id}/dod-coverage)

### S17.4: Review Rounds (2 weeks, ~12 pts)
- [ ] 8.5 Implement review round creation (POST /tasks/{id}/review-rounds)
- [ ] 8.6 Implement review verdict (POST /review-rounds/{id}/verdict)
- [ ] 8.7 Implement acceptance criteria (CRUD)

### S17.5: Notifications & Reports (2 weeks, ~10 pts)
- [ ] 9.1 Implement in-app notifications
- [ ] 9.2 Implement report generation
- [ ] 9.3 Implement dashboard stats API
- [ ] 9.4 Implement graceful shutdown

## Acceptance Criteria

- [ ] Agent can claim, heartbeat, release tasks
- [ ] Clarification flow works end-to-end
- [ ] Evidence can be attached and verified
- [ ] DoD coverage is calculated
- [ ] Review rounds work with findings and verdicts
- [ ] Notifications are created and displayed
- [ ] Reports can be generated
- [ ] All new endpoints have tests
- [ ] Frontend has unit tests
- [ ] E2e tests cover critical flows
- [ ] Pipeline passes

## Technical Notes

- Use existing models (task_claim, heartbeat, clarification_request, evidence, review_round, etc.)
- Build on existing auth middleware (M7)
- Use Redis for stale detection (M8)
- Keep MVP scope — email/webhook notifications in future

## As built (TASK-0207 audit, 2026-11-12)

Umbrella закрывается как трекер: `ROADMAP_UNIFIED.md:155` фиксирует
`0.17.0 | M15 ✅ | 4/4 | DONE`, проект ушёл до 0.22.0.

Составляющие подтверждены кодом и тестами: claim/heartbeat/stale
(7.1–7.3), agent auth (7.4), clarifications (7.5–7.6), evidence/DoD
(8.1–8.4), review rounds/verdict/AC (8.5–8.7), notifications/reports/
dashboard stats (9.1–9.3), frontend + e2e. Таргетный прогон —
**86 passed** (8 файлов, включая clarification, reaper, inbox, lifecycle,
agent detail).

**Реальные остатки → TASK-0208:**
- 7.7 REST `GET /tasks/{id}/context-pack` отсутствует; есть только
  MCP-ресурс `context_pack://project` (`app/mcp/resources.py:11`).
- 9.4 graceful shutdown: `main.py:50-52` — `task.cancel()` без `await`.
