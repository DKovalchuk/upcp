# Documentation Index

Read only what is needed for the current task.

| Doc | Purpose | Read when |
|---|---|---|
| `00-vision.md` | Product vision | Starting a new feature or milestone |
| `01-principles.md` | Engineering principles | Making trade-offs |
| `02-architecture.md` | System architecture | Creating modules or services |
| `03-domain-model.md` | Entities and relationships | Changing data model |
| `04-spec-flow.md` | Spec Flow + Design Gate: lifecycle, levels, P1–P17, approval | Creating specs/tasks or starting implementation |
| `05-ddd.md` | Domain boundaries | Adding contexts/modules |
| `06-tdd.md` | Testing workflow | Writing code |
| `07-token-economy.md` | Token-saving rules | Prompting agents |
| `08-coding-standards.md` | Code style and limits | Writing or reviewing code |
| `09-testing-standards.md` | Test structure | Writing tests |
| `10-git-conventions.md` | Branches/commits: feature, batch, track/spike pointers | Committing work |
| `11-docker-and-ports.md` | Docker ports and environments | Running locally |
| `ENVIRONMENTS.md` | Login/passwords for stage/dev/test | Setting up or logging into environments |
| `12-bootstrap-plan.md` | Milestones and first tasks; the `bootstrap_upcp.py` scaffold now ships Design Gate, P1–P17, batch rules and the templates (TASK-0192) | Planning implementation |
| `13-model-routing.md` | Routine vs Pro models, escalation, agent roles (inherit + leader-applied routing) | Choosing a model or delegating to a role |
| `14-dev-infra-vision.md` | Dev infrastructure vision: AI agent teams, KB, branch tracks | Working on dev-infra or AI tooling |
| `kb/README.md` | Knowledge base: retrieval map, conflict hierarchy, layer-2 triggers | Looking up knowledge or judging a KB change |
| `contracts/*` | Generated API/DB/migration contracts (CI `docs:contracts` keeps them true) | Needing endpoints, schema or migrations |
| `kb/library-notes.md` | Version-pinned self-hosted library notes | Library behaviour in our versions |
| `decisions.md` | Append-only decisions | Recording assumptions |

## Templates and design

| Doc | Purpose | Read when |
|---|---|---|
| `templates/SPEC-template.md` | Feature spec | Creating a spec |
| `templates/DESIGN-template.md` | Feature design: current state, target, decisions, tests | Designing a feature |
| `templates/TASK-template.md` | Task with design/micro-design and design gate | Creating a task |
| `templates/BATCH-template.md` | Batch MR description: members, order, risks, rollback | Opening a batch MR |
| `design/DESIGN-XXXX-*.md` | Feature design docs (current: `DESIGN-0030-design-gate.md`, `DESIGN-0036-race-hunting-contour.md`, `DESIGN-0038-finding-delivery.md`, `DESIGN-0039-contour-trust.md`) | Reviewing or implementing a feature |

## UPCP v2 Planning (2026-07-27)

| Doc | Purpose |
|---|---|
| `planning/upcp-v2-kickoff.md` | Current state, target vision, milestones, assumptions |
| `planning/upcp-v2-planning-report.md` | Full planning report with domain model, state machines, API/MCP contracts |

### PRD

| Doc | Purpose |
|---|---|
| `prd/upcp-v2.md` | Full PRD for v2 |
| `prd/agent-workflow.md` | Agent workflow specification |
| `prd/evidence-and-review.md` | Evidence and review specification |
| `prd/human-control-ux.md` | Human control UX specification |

### Architecture

| Doc | Purpose |
|---|---|
| `architecture/system-context.md` | System context and actors |
| `architecture/ddd-contexts.md` | Bounded contexts |
| `architecture/data-model.md` | Target data model |
| `architecture/api-design.md` | API design principles |
| `architecture/mcp-tools.md` | MCP tool catalog |
| `architecture/agent-workflow-state-machine.md` | State machines |
| `architecture/review-engine.md` | Review engine design |
| `architecture/observability.md` | Observability stack |
| `architecture/secrets-management.md` | Secret provider abstraction |
| `architecture/rate-limiting.md` | Rate limiting design |
| `architecture/multi-org-readiness.md` | Multi-org architecture |

### Security

| Doc | Purpose |
|---|---|
| `security/auth-rbac.md` | Auth and RBAC specification |
| `security/agent-permissions.md` | Agent permission model |
| `security/secrets-handling.md` | Secret management rules |
| `security/rate-limiting.md` | Rate limiting specification |
| `security/audit-events.md` | Required audit events |
| `security/threat-model.md` | STRIDE threat model |
| `security/secure-deployment.md` | Deployment security checklist |

### Agent

| Doc | Purpose |
|---|---|
| `agent/agent-playbook.md` | Agent operating guide |
| `agent/agent-onboarding.md` | Agent onboarding |
| `agent/mcp-tools.md` | MCP tools reference |
| `agent/cli-commands.md` | CLI commands reference |
| `agent/error-codes.md` | Error code catalog |
| `agent/context-packs.md` | Context pack tiers |
| `agent/review-agent.md` | Agent reviewer guide |

### UX

| Doc | Purpose |
|---|---|
| `ux/information-architecture.md` | Navigation and IA |
| `ux/attention-dashboard.md` | Attention dashboard spec |
| `ux/project-drilldown.md` | Project drill-down UX |
| `ux/task-detail.md` | Task detail UX |
| `ux/agent-center.md` | Agent center UX |
| `ux/evidence-and-review-ui.md` | Evidence/review UI |
| `ux/notifications.md` | Notifications UX |
| `ux/design-system.md` | Design system reference |

### Ops

| Doc | Purpose |
|---|---|
| `ops/docker-compose.md` | Docker configuration |
| `ops/environments.md` | Environment model: dev/test/stage/prod, ports, who deploys what |
| `ops/ci-quality-gates.md` | CI quality gate: tiers, failure policy, reports, local runs |
| `ops/parallel-work.md` | Parallel lanes: ownership, task ranges, worktrees, side-quest protocol | Working in parallel with another session or lane |
| `ops/commit-before-response.md` | Mutating-handler inventory and the commit-before-response contract (TASK-0211) | Auditing a write handler, checking the EXEMPT debt |
| `ops/race-hunting.md` | Race contour runbook: stand, profiles, verdicts, promotion, CI gating (SPEC-0036) | Hunting concurrency bugs, triaging a race run |
| `ops/race-taxonomy.md` | Race classes T1–T15 and oracles O1–O13: what each means, what is implemented, how to add a probe | Choosing what to probe next, writing a hypothesis |
| `ops/merge-batches.md` | Batch merge process, limits, failure handling, journal |
| `ops/branch-tracks.md` | track/spike branches: cadence, sync/promote gates, time-box |
| `ops/ci-retention.md` | Registry/image retention rules + cleanup jobs |
| `ops/observability-stack.md` | Observability setup |
| `ops/grafana-dashboards.md` | Dashboard specifications |
| `ops/gitlab-tooling.md` | GitLab CE capability inventory and usage map for every process (probed 2026-11-13) |
| `ops/perf-review-agent.md` | Perf event reports: triggers, Telegram delivery, cooldowns, operations (TASK-0305) |
| `ops/backup-restore.md` | Backup/restore procedures |
| `ops/troubleshooting.md` | Common issues |
| `ops/runbook-rate-limiting.md` | Rate limiting runbook |
| `ops/runbook-stale-claims.md` | Stale claims runbook |

### Testing

| Doc | Purpose |
|---|---|
| `testing/test-plan.md` | Test plan |
| `testing/performance-baselines.md` | Perf SLI/SLO/budget table, reproduction commands, verdict policy (SPEC-0035) |
| `testing/permission-matrix-tests.md` | Permission matrix tests |
| `testing/mcp-contract-tests.md` | MCP contract tests |
| `testing/e2e-critical-flows.md` | E2E critical flows |
