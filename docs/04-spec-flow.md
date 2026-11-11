# Spec Flow

All non-trivial work follows Spec Flow: a spec, a designed and approved
implementation, then code.

## Lifecycle

```text
Idea
→ Spec
→ Design
→ Red tests (allowed before approval — they are part of the design)
→ Review with Dmitry
→ APPROVED
→ Implementation (green)
→ Verification
→ Review
→ Done
```

Task statuses:

```text
backlog → design → ready → in_progress → blocked → done
```

`ready` means "design approved; implementation may start". Only Dmitry
approves. The agent may set `design` and propose `ready`, but must not set
`ready` without a recorded approval.

These statuses apply to development task files in `tasks/`, not to the UPCP
product task lifecycle (`docs/agent/agent-playbook.md`).

## Levels

| Level | When | Design artifact | Approval |
|-------|------|-----------------|----------|
| **micro** | typo, docs wording, one-line fix with an existing test, config value; < 30 min | 3-line `## Micro-design`: what / where / how to verify | one explicit "go" in chat, recorded in the task |
| **standard** | behavior change, 1–3 files, one context, no public contract/schema/auth change | `## Design` in the task file | recorded in the task |
| **feature** | new capability, > 3 files or > 1 context, API/schema/auth/security change, unclear requirements | `specs/SPEC-XXXX` + `design/DESIGN-XXXX-*.md` + task decomposition | recorded in the spec; tasks inherit it |

If in doubt, choose the higher level.

## Artifacts

```text
specs/SPEC-XXXX-short-name.md       # problem, goals, non-goals, methods, design,
                                    # requirements, AC, testing/verification,
                                    # practices, token economy, risks, DoD
design/DESIGN-XXXX-short-name.md    # feature: current state, target, decisions, tests
tasks/TASK-XXXX-short-name.md       # task: design delta, AC, evidence
docs/templates/                     # SPEC / DESIGN / TASK templates
```

- **feature**: spec + design doc + task decomposition.
- **standard**: task with `## Design`.
- **micro**: task with `## Micro-design`.
- Design describes contracts and decisions, not future implementation code.
  Signatures, schemas, and invariants are welcome; code snippets are limited
  to contracts and ≤ 10 lines.

## What the design must contain

1. **Current state** — call path in plain language; files + key symbols
   (classes/functions) with one-line responsibility; tables, cache keys,
   external calls; existing tests; relevant smells.
2. **Target** — components and responsibilities; interfaces/contracts
   (signatures, endpoints, request/response, status/error codes); data model
   and migration/rollback; main and failure sequences.
3. **Decisions** — `D1..Dn`; at least two alternatives for each material
   choice, trade-offs and rationale. No unresolved TBD.
4. **Tests** — AC ↔ test matrix: positive / negative / boundary × unit /
   integration / e2e / contract; red evidence.
5. **Operations** — config/env/flags, security (auth, validation, secrets),
   observability (logs, metrics, traces, alerts).
6. **Refactoring** — triggers hit and the chosen decision.
7. **Delivery** — task decomposition and dependencies, rollout, rollback,
   verification commands.
8. **Open questions** — 0, or deferred with owner/date/task.

## Review packet

Present these nine blocks in this order:

1. What changes and why.
2. How it works now (code map and data flow in plain language).
3. How it will work (components, contracts, flows, failures).
4. Decisions and alternatives (`D1..Dn`).
5. Tests and red evidence.
6. Risks, rollback, observability.
7. Refactoring: what is done now, what is deferred (with deadline).
8. Open questions.
9. Approval request.

Every material remark becomes a decision or an open question; update the
design before approval.

## Approval

Only Dmitry approves. Record the exact phrase:

```markdown
## Design gate
- Level: feature
- Design: design/DESIGN-XXXX-short-name.md
- Red evidence: <file/test> — N failed (log) | n/a (docs-only) — verification plan
- Open questions: 0
- Review: Dmitry YYYY-MM-DD — Q1–Qn answered
- Approved: Dmitry YYYY-MM-DD — "<exact phrase>"
- Approved scope: AC1–ACn, D1–Dn
- Reopen: material change → REOPENED + new approval
```

Silence, emoji, or a general "ok" without review is not approval.

**Reopen.** A material change after approval — scope, AC, public contract,
schema, auth/security, test strategy, dependency — reopens the gate:
mark `REOPENED`, update the design, get a new approval. Minor implementation
details (variable names, file split inside the module, test data) do not
reopen, but are recorded as as-built.

**Emergency.** Production incident or security issue: only with Dmitry's
explicit "hotfix, no design". Apply the minimal fix and a test, record the
hotfix in the task, and create the retro design and follow-up task within
one working day. A second hotfix in the same area triggers a refactor task.

## Planning complete: P1–P17

All items must be green with evidence. Anything unresolved → stop.

| # | Criterion | Evidence |
|---|-----------|----------|
| P1 | Problem and impact stated with evidence (incident, log, metric, test, reproduction), not assumption | spec §Problem |
| P2 | Goals measurable; non-goals explicit | spec §Goal/Non-goals |
| P3 | Current-state code map verified against real files (paths + symbols, date) | design §Current state |
| P4 | Current flow and data touched described in plain language | design §Current state |
| P5 | Target components/responsibilities and interfaces/contracts written | design §Target |
| P6 | Data model changes + migration/rollback, or "none" | design §Data |
| P7 | Main and failure sequences (errors, status codes, retries/timeouts) | design §Flows |
| P8 | Config, security, observability covered | design §Operations |
| P9 | ≥ 2 alternatives per material decision; decision IDs; no TBD | design §Decisions |
| P10 | Refactoring decision: now / separate task / debt with trigger and deadline | design §Refactoring |
| P11 | AC ↔ test matrix covers positive/negative/boundary and required test types | design §Tests |
| P12 | Red tests written and failing (docs-only: verification plan instead) | test log / design §Tests |
| P13 | Tasks decomposed, dependencies and order defined, each ≤ 1 bounded context | spec §Tasks |
| P14 | Risks with mitigations, rollout/rollback, verification commands | design §Delivery |
| P15 | Open questions = 0, or deferred with owner/date/task | design §Open questions |
| P16 | Dmitry reviewed the design; approval recorded with date and exact phrase | `## Design gate` |
| P17 | Scope frozen; reopen rule acknowledged | `## Design gate` |

P1–P17 green + approval = planning is complete and implementation may start.

## Refactoring triggers

| Trigger | Threshold | Decision |
|---------|-----------|----------|
| File/function/nesting size | > 300 lines / > 40 lines / > 3 levels, and the change adds code | refactor now or extract first |
| Duplication | third implementation of the same logic | extract a shared component |
| Layer violation | presentation → DB/Redis directly; another context's internals imported | refactor now (correctness/security) or block |
| Change width | one behavior requires > 3 files | check for a missing seam/abstraction |
| Test seam | tests patch private functions/globals; no seam without DB/network | introduce the seam first |
| Recurrence | > 2 fixes/incidents in the same area in 30 days | separate refactor task before the next change |
| Contract | public change is easier after extraction | extract before the feature |

Record one of three decisions in the design:

1. **Refactor now** — small, same context, covered by tests.
2. **Separate refactor task first** — structural, cross-context, or risky;
   it blocks the feature.
3. **Accept debt** — follow-up task with a trigger and deadline (no later
   than the next milestone). No silent debt.

## Templates

- `docs/templates/SPEC-template.md`
- `docs/templates/DESIGN-template.md`
- `docs/templates/TASK-template.md`

## Examples

**micro**

```text
Micro-design: fix a typo in README.md §Install; verify with grep "instal ".
Approved: Dmitry 2026-11-08 — "go".
```

**standard**

```text
Design: current state — health router calls HealthService.status();
target — add `version` to the response contract; files — health/router.py,
health/service.py; tests — 1 positive, 1 negative, 1 boundary; risk — none;
refactor — none. Open questions: 0.
```

**feature**

```text
Spec SPEC-XXXX + DESIGN-XXXX: current state map, target components,
contracts, migrations, alternatives D1–D5, AC ↔ test matrix, rollout.
Tasks TASK-XXXX..XXXX with dependencies. Approved by Dmitry before code.
```

## Rules

- No feature without a spec.
- No standard/feature implementation without an approved design.
- No production code before approval; red tests are allowed.
- No Done without DoD.
- Unclear task → clarification task.
- Material change → reopen the gate.
- Docs-only changes use a verification plan (V1..Vn) instead of red tests.
