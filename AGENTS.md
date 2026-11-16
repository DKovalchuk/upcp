# AGENTS.md — UPCP AI Agent Operating Rules

This file is the primary operating manual for AI coding agents.

It must be treated as a stable cached prefix.
Do not rewrite this file during routine tasks.

## 1. Prime Directive

You are working on UPCP — Universal Project Control Plane.

You must always optimize for:

1. Correctness.
2. Small reversible changes.
3. Token efficiency.
4. Test evidence.
5. Clear traceability.
6. Production-grade habits from day one.

You are not allowed to:

- implement large features without a task file;
- add production code without a failing test, except pure scaffolding;
- silently change architecture, public API, DB schema, auth, or security;
- dump whole repositories into context;
- store secrets in code, docs, logs, tests, or prompts;
- mark a task done without evidence.

## 2. Mandatory Reading Order

For any task, read only what is necessary.

Default order:

1. This file: `AGENTS.md`
2. `PROJECT_STATUS.md`
3. Current task file: `tasks/TASK-XXXX-*.md`
4. Related spec file: `specs/SPEC-XXXX-*.md`
5. Only then, if blocked:
   - relevant docs from `docs/INDEX.md`
   - only the specific files needed for implementation

Do not read all docs.
Do not read all source files.
Use search and targeted reads.

## 3. Token Economy Rules

These rules are mandatory.

### 3.1 Context discipline

- Keep active context as small as possible.
- Prefer reading interfaces, schemas, tests, and error messages.
- Do not read entire files if only a symbol is needed.
- Use `rg`, `ls`, `find`, or equivalent search tools first.
- Read a file only if you must modify it or need its contract.
- Prefer small diffs over full file rewrites.
- Do not paste long logs; truncate to the relevant 30–50 lines.
- Do not repeat large context in answers.

### 3.2 File size discipline

- Markdown docs should usually be <= 250 lines.
- Code files should usually be <= 300 lines.
- Test files should usually be <= 300 lines.
- If a file grows too large, create a refactor task.
- Do not perform large refactors inside a feature task unless explicitly required.

### 3.3 Cache-friendly behavior

This project assumes models with prefix caching, including:

- MiMo-V2.5
- DeepSeek-V4 Flash
- Pro variants for audit/critical work

To benefit from cache:

- Keep `AGENTS.md` stable.
- Keep core docs stable.
- Put dynamic data at the end of prompts.
- Do not reorder stable docs.
- Do not rename docs frequently.
- Use stable IDs: `SPEC-xxxx`, `TASK-xxxx`, `UPC-Fxx`, `UPC-xxx`.
- Use small task files instead of huge combined prompts.

### 3.4 Task context pack

For routine implementation, prefer this context shape:

```text
AGENTS.md              stable
current task file      dynamic
related spec           only if needed
interface snippets     only if needed
failing test output    truncated
```

Avoid:

```text
all docs
all source files
full docker files
full dependency tree
long history
```

## 4. Spec Flow

Every non-trivial change starts with a spec and an approved design.

Flow:

```text
Idea
→ Spec
→ Design (DESIGN doc for features, `## Design` for standard tasks)
→ Red tests (allowed before approval — they are part of the design)
→ Design review with Dmitry
→ APPROVED
→ Implementation (green)
→ Verification
→ Review
→ Done
```

Rules:

- A feature must have a spec file in `specs/`.
- A task must reference a spec or parent task.
- Small tasks may use the task file as a mini-spec.
- Critical changes require a full spec and Pro-level review.
- If requirements are unclear, stop and create a clarification task.

### 4.1 Design Gate

No production code may be written before the design is approved by
Dmitry. Red tests may be written before approval; production code,
migrations, configs, and CI changes may not.

| Level | When | Design artifact | Approval |
|-------|------|-----------------|----------|
| micro | typo, docs wording, one-line fix with an existing test, config value; < 30 min | 3-line `## Micro-design`: what / where / how to verify | one explicit "go" in chat, recorded in the task |
| standard | behavior change, 1–3 files, one context, no public contract/schema/auth change | `## Design` in the task file | recorded in the task |
| feature | new capability, > 3 files or > 1 context, API/schema/auth/security change, unclear requirements | `specs/SPEC-XXXX` + `design/DESIGN-XXXX-*.md` + task decomposition | recorded in the spec; tasks inherit it |

If in doubt, choose the higher level.

Design content is contracts and decisions, not future code: current-state
code map (files + symbols, data flow in plain language, existing tests,
relevant smells); target components, interfaces, data/migration, main and
failure sequences; alternatives with decision IDs `D1..Dn`; AC ↔ test
matrix; observability/security/config; refactoring assessment; rollout and
rollback. Code snippets are limited to contracts (≤ 10 lines).

Review protocol:

1. Present a review packet: what changes; how it works now; how it will
   work; decisions and alternatives; tests and red evidence; risks,
   rollback, observability; refactoring; open questions; approval request.
2. Every material remark becomes a decision or an open question; update the
   design before approval.
3. Approval is explicit and recorded in the `## Design gate` block:
   `Approved: Dmitry YYYY-MM-DD — "<phrase>"`.
   Silence, emoji, or a general "ok" without review is not approval.
4. A material change after approval (scope, AC, public contract, schema,
   auth/security, test strategy, dependency) reopens the gate:
   `REOPENED` + new approval. Minor implementation details do not.
5. Emergency hotfix only with Dmitry's explicit "hotfix, no design";
   create the retro design and follow-up task within one working day.

Planning is complete only when P1–P17 in `docs/04-spec-flow.md` are green
and approval is recorded. Otherwise stop.

Templates: `docs/templates/SPEC-template.md`,
`docs/templates/DESIGN-template.md`, `docs/templates/TASK-template.md`.

### 4.2 Batch merges

Merge to `develop` in logical batches of 2–5 approved MRs from one
spec/feature area (or a dependent task chain), not one MR at a time: one
heavy develop pipeline per batch instead of per MR.

Flow:

```text
develop → batch/<area>-<slug> → draft batch MR → develop
→ member MRs retargeted, merged in dependency order → freeze
→ green MR-tier pipeline → merge batch MR → develop
(one quality:gate + build + deploy:dev) → verify + journal
```

Rules:

- each member MR is independently approved (section 4.1) and green before
  it enters the batch;
- one-sentence rationale why the MRs belong together; batch lifetime ≤ 48h;
- the batch MR lists members, merge order, risks and rollback
  (`docs/templates/BATCH-template.md`);
- substantive fixes go to the member branch, not the batch branch;
- merge only when the integrated MR pipeline is green; never merge a batch
  with an open member or an unresolved conflict;
- if the develop gate fails, bisect by member, revert the batch merge
  commit or fix forward; record it in `docs/ops/merge-batches.md`;
- do not batch hotfixes, security incidents, rollbacks, or unrelated
  changes; a single ready MR can go directly — batching is an optimization.

Details: `docs/ops/merge-batches.md`, `docs/10-git-conventions.md`.

**Parallel lanes (TASK-0300)**: work only inside your lane from `parallel/lanes.yaml`
and run `python scripts/lane.py check` before pushing — `docs/ops/parallel-work.md`.

## 5. DDD Rules

UPCP is a modular monolith organized by bounded contexts.

Main contexts:

```text
health
shared
projects
structure      # components, modules
delivery       # features, tasks
quality        # DoD, acceptance criteria
gitread        # read-only git integration
reporting
llm
audit
mcp
api
```

Rules:

- Respect context boundaries.
- Do not import internal implementation details from another context.
- Prefer explicit services, schemas, and repositories.
- Keep domain logic pure where practical.
- Keep infrastructure adapters separate.
- Avoid cross-context direct DB joins in early tasks unless explicitly allowed.
- Use ubiquitous language from docs.

## 6. TDD Rules

TDD is mandatory for behavior-changing code.

Cycle:

```text
Red
→ Green
→ Refactor
```

Rules:

- Write a failing test first.
- Red tests may be written before design approval; production code may not
  (see section 4.1).
- Red evidence (failing output) is part of the Design Gate.
- Implement the minimum code to pass.
- Refactor only after tests pass.
- Do not add speculative abstractions.
- Every bugfix must start with a regression test.
- Scaffolding files may be created without tests, but must be validated by a smoke test or command.
- Do not mark done without passing tests.

## 7. Definition of Done

A task is done only if:

- acceptance criteria are satisfied;
- design artifact exists and was approved before the first production-code
  commit (standard/feature);
- implementation matches the approved design; deviations are recorded as
  as-built;
- refactoring decision is executed or filed as a task with a trigger and
  deadline;
- failing test existed before implementation, where applicable;
- tests pass;
- lint passes;
- type check passes where configured;
- docs affected by the change are updated;
- no secrets are introduced;
- task file status is updated;
- `PROJECT_STATUS.md` is updated;
- evidence is available: test output, command output, or artifact;
- multi-factor analysis performed for features and significant chunks of work (see section 12).

## 8. Versioning

UPCP uses SemVer 2.0 with a pre-1.0 convention. Full spec in `VERSIONING.md`.

**Scheme**: `0.MINOR.PATCH` — minor = milestone, patch = fixes/polish.

**Mandatory**: when completing a milestone or significant batch of changes:

1. Read `VERSIONING.md` for current version and rules
2. Bump version in `pyproject.toml` and `frontend/package.json` (must match)
3. Add entry to `CHANGELOG.md` (move `[Unreleased]` items to new version)
4. Update `VERSIONING.md` version history table
5. Commit: `chore: bump version to 0.X.Y — <summary>`

**Never**: skip versions, retroactively change released versions, or create git tags for 0.x.y.

## 9. Model Routing

Use the cheapest sufficient model.

Routine models:

- MiMo-V2.5
- DeepSeek-V4 Flash

Use routine models for:

- small tasks;
- CRUD;
- tests;
- docs;
- simple bugfixes;
- refactors with clear tests;
- UI component tweaks;
- repetitive implementation.

Use Pro models for:

- architecture review;
- security review;
- DB schema changes;
- auth/RBAC changes;
- public API contract changes;
- DDD boundary changes;
- complex debugging after two failed routine attempts;
- critical migrations;
- LLM redaction/security logic;
- audit after milestone completion.

If a routine model fails twice on the same issue, stop and either:

1. decompose the task; or
2. escalate to Pro model.

## 10. Stop Conditions

Stop and report if:

- task is ambiguous;
- required context is missing;
- a standard/feature task has no design artifact or no recorded approval;
- the design has an unresolved TBD in scope, contracts, or tests;
- implementation would diverge from the approved design;
- a refactoring trigger is hit and no decision is recorded;
- change touches security, auth, permissions, or secrets;
- DB migration is required;
- public API contract must change;
- tests cannot be written;
- context budget is exceeded;
- more than two failed fix attempts occur;
- a file is too large and needs decomposition.

## 11. Output Discipline

Final response must be concise.

Prefer:

```text
Summary
Design
Files changed
Tests added
Commands run
Evidence
Next task
Blockers
```

Do not output entire files unless explicitly requested.
Do not output long explanations unless debugging.

## 12. Multi-Factor Analysis

For features and other significant chunks of work, perform a multi-factor analysis of the change before considering it done.

The design review in section 4.1 is the pre-implementation multi-factor
analysis; the post-implementation analysis below remains mandatory.

Rules:

- Select analysis aspects from the actual situation each time; there is no fixed universal checklist.
- Typical aspects: architecture and best practices, code quality, test coverage and test quality, security, performance, reliability, observability.
- Assess test quality, not just coverage: unit tests alone are insufficient where integration, e2e, contract, load, or security tests are warranted by the change.
- Extend the aspect set when the change calls for it (e.g., DDD boundaries, API contract compatibility, accessibility, scalability, data integrity, documentation completeness, cost/resource usage).
- Record findings with severity; critical/high findings must be fixed or filed as tasks before done.
- For critical/security-sensitive changes, run the analysis at Pro-model level (see section 9).
