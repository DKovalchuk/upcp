# SPEC-XXXX — <short name>

**Status:** draft | design | review | approved | implementing | done
**Created:** YYYY-MM-DD
**Owner:** Dmitry
**Source:** <request, incident, audit, metric>
**Design:** `design/DESIGN-XXXX-<slug>.md`
**Tasks:** TASK-XXXX, TASK-XXXX

## 1. Problem

State the problem with evidence: incident, log, metric, failing test, or
reproduction. No assumptions.

| # | Problem | Evidence | Consequence |
|---|---------|----------|-------------|
| 1 | | | |

## 2. Goal

Measurable outcomes (what changes for the user or the system).

## 3. Non-goals

What is explicitly out of scope.

## 4. Requirements (Given/When/Then)

- **R1.** Given <condition>, When <action>, Then <observable result>.
- **R2.** ...

Include positive, negative, and boundary behavior.

## 5. Acceptance Criteria

- **AC1.** Given ..., When ..., Then ...
- **AC2.** ...

Each AC must be verifiable by a test, command, or artifact.

## 6. Risks and mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| | | |

## 7. DoD

- [ ] AC satisfied with evidence.
- [ ] Design approved before production code.
- [ ] Tests (unit/integration/e2e as required) green.
- [ ] Lint/type check green.
- [ ] Docs, `PROJECT_STATUS.md`, task status updated.
- [ ] No secrets introduced.
- [ ] Multi-factor analysis performed.
- [ ] Refactoring decision recorded.

## 8. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-XXXX | | — |

## Design gate

- Level: feature
- Design: `design/DESIGN-XXXX-<slug>.md`
- Red evidence: <test/file> — N failed (log) | n/a — verification plan
- Open questions: 0
- Review: Dmitry YYYY-MM-DD — Q1–Qn answered
- Approved: — (only Dmitry)
- Approved scope: —
- Reopen: material change → `REOPENED` + new approval
