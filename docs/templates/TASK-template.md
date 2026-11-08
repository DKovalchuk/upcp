# TASK-XXXX — <short name>

**Spec:** `specs/SPEC-XXXX-<slug>.md` (feature) | mini-spec (standard/micro)
**Design:** `design/DESIGN-XXXX-<slug>.md` (feature) | `## Design` below (standard)
**Status:** backlog | design | ready | in_progress | blocked | done
**Level:** micro | standard | feature
**Branch:** `<type>/TASK-XXXX-<slug>`
**Created:** YYYY-MM-DD

## Goal

Concrete, verifiable outcome. Keep 3–5 measurable goals in front of you.

## Non-goals

What is explicitly out of scope.

## Design

> standard/feature only. Feature tasks reference the DESIGN doc and list only
> the task delta. Delete this section for micro.

- **Current state:** entry point → layers → data; files + symbols.
- **Target/contract:** behavior, interfaces, errors, data changes.
- **Files/symbols:** what will be touched and why.
- **Test matrix:** AC ↔ test (positive / negative / boundary × type).
- **Refactor check:** triggers hit and decision (now / separate task / debt).
- **Risks:** what could go wrong and the mitigation.

## Micro-design

> micro only. Delete this section for standard/feature.

- What: one line.
- Where: file/symbol.
- Verify: command or test.

## Acceptance Criteria

- [ ] **AC1** Given ..., When ..., Then ...
- [ ] **AC2** ...

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | | unit | AC1 |

Red evidence (failing output) may be produced before approval.

## Open questions

None, or list with owner/date/task.

## Design gate

- Level: <micro|standard|feature>
- Design: <path or section>
- Red evidence: <test/file> — N failed | n/a — verification plan
- Open questions: 0
- Review: Dmitry YYYY-MM-DD — Q1–Qn answered
- Approved: — (only Dmitry)
- Approved scope: —
- Reopen: material change → `REOPENED` + new approval

## DoD

- [ ] AC satisfied with evidence.
- [ ] Design approved before the first production-code commit.
- [ ] Implementation matches the design; deviations recorded as as-built.
- [ ] Tests green; lint/type check green.
- [ ] Docs and `PROJECT_STATUS.md` updated.
- [ ] No secrets introduced.
- [ ] Refactoring decision executed or filed.
- [ ] Task status updated.

## Evidence

- Commands run and their output (truncated to the relevant lines).
- Test counts and coverage.
- Artifacts, logs, screenshots, live checks.
