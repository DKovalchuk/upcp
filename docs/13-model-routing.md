# Model Routing

Use the cheapest sufficient model.

## Routine models

Use:

- MiMo-V2.5
- DeepSeek-V4 Flash

For:

- small implementation tasks;
- tests;
- docs;
- simple bugfixes;
- small refactors;
- UI component work;
- repetitive CRUD;
- validation logic;
- report templates.

## Pro models

Use Pro variants for:

- architecture review;
- security review;
- DB schema changes;
- migrations;
- auth/RBAC;
- permission model;
- secret handling;
- LLM redaction;
- public API contract changes;
- DDD boundary changes;
- performance issues;
- complex debugging;
- milestone audit.

## Escalation rules

Escalate to Pro if:

- routine model fails twice on same issue;
- task touches critical modules;
- context is too large for routine model;
- change is irreversible;
- security or data integrity is involved.

## Critical modules

These require Pro review:

```text
auth
permissions
audit
db migrations
secret handling
LLM redaction
API contract changes
quality gate logic
```

## Roles and model routing

Nine project roles live in `.qwen/agents/` (`SPEC-0033`). Their frontmatter
carries `name`, `description`, `tools` and — for the four read-only roles —
`approvalMode: plan` (the second lock on top of the tool allowlist). **No
`model` key**: a role inherits the session model. The **leader** (main
session) applies this document's routing when delegating; role bodies
restate the guidance as `Model intent: fast|Pro` (e.g.
`.qwen/agents/documenter.md:55`).

| Role | Intent |
|---|---|
| planner | Pro for feature design, fast for routine decomposition |
| backend-developer | fast; Pro for auth, DB schema, public contract |
| frontend-developer | fast; Pro for complex UX or public contract |
| database-architect | Pro for schema and migrations |
| qa-engineer | fast; Pro for security negatives and contract tests |
| aspect-reviewer | Pro for critical modules (auth, schema, quality gate) |
| cybersecurity-engineer | Pro |
| doc-researcher | fast; Pro for security and incompatible versions |
| documenter | fast |
| race-hunter | Pro для гипотез и разбора вердиктов, fast для прогонов контура |

Rules:

- Pro is mandatory for architecture/design, DB schema and migrations,
  security review, reviews of critical modules (list above) and public API
  contract changes.
- Fast is the default for routine work: docs, tests, small implementation,
  CRUD, report templates, running the race contour on an existing set of
  hypotheses (`tests/race/runner.py`).
- Hypotheses and verdict triage are Pro work: a wrong hypothesis costs a
  nightly run, a wrong verdict turns a flake into a fake bug. Skills:
  `openapi-race-hypotheses`, `concurrency-scenario-generator`,
  `flake-triage` (TASK-0221).
- A role never selects its own model; if the work turns critical mid-task,
  the leader escalates per "Escalation rules" above.
- Why not `model: fast` in role files (`DESIGN-0033` D1): the project
  `fastModel` alias is unverified, so an unresolved `fast` silently falls
  back to inherit and hides a routing mistake. Per-role models are
  revisited once `fastModel` is pinned.
- New role lifecycle: card → file → pilot → adjust → accept
  (`SPEC-0033` §9).

See `specs/SPEC-0033-agent-role-catalog.md` §4.4/§9 and
`design/DESIGN-0033-agent-role-catalog.md` (D1).
