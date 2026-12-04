# DESIGN-0033 — Agent role catalog: nine roles as code

**Spec:** `specs/SPEC-0033-agent-role-catalog.md`
**Level:** feature
**Status:** approved
**Owner:** Dmitry
**Approved:** Dmitry 2026-11-11 — "Да, давай делать агентов"

> Contracts and decisions only. Code snippets are limited to contracts and
> ≤ 10 lines.

## 1. Current state

### 1.1 Code map (verified against real files 2026-11-11)

| File | Key symbols | Responsibility |
|------|-------------|----------------|
| `~/.qwen/agents/aspect-reviewer.md` | frontmatter `name/description/approvalMode/tools`; sections Область / Аспекты / Правила / Формат ответа | the only working role; read-only, `approvalMode: plan` |
| `.qwen/settings.json` | `channels`, `serve`, `fastModel: "coder-model"`, `tools` | no `agents` key; no project role registry |
| `docs/13-model-routing.md` | routine vs Pro categories; escalation after 2 failures | model policy |
| `~/.qwen/workflows/aspect-review-fanout.js` | resolves `agentType: 'aspect-reviewer'`, one lens per agent | fan-out review |
| `~/.qwen/extensions/qwen-orchestrator.disabled/` | 24 agent files, PascalCase tools, nonexistent MCP tools, no `agents` key in `qwen-extension.json` | dead role set — must not be copied |

### 1.2 Flow in plain language

The main session delegates work with an ad-hoc prompt: it names tools, asks
for a result, and receives free-form text. Only `aspect-reviewer` has a
stable contract, because a workflow calls it by name and parses its table.
There is no project catalog, so role knowledge is re-created per session.

### 1.3 Data and external calls

No runtime data. Role files are markdown + YAML frontmatter read by Qwen
Code; skills are resolved from `~/.qwen/skills` (progressive disclosure);
the model is assigned by the harness or the role.

### 1.4 Existing tests

None for role files. `aspect-review-fanout.js` is the only consumer with an
implicit contract (text rows). Gap: a broken frontmatter or a write tool in
a reviewer role is discovered only at delegation time.

### 1.5 Relevant smells

- One role lives in the user directory, two levels above the project it
  serves; changes are invisible to git.
- `fastModel` in project settings points to `"coder-model"`, while the user
  setting points to a concrete fast model — an unresolved `model: fast`
  silently falls back to inherit.
- The disabled extension duplicates 8 of the 9 target roles with drifted
  tool names; copying it would import dead prompts and fake MCP tools.

## 2. Target design

### 2.1 Components and responsibilities

Nine files in project `.qwen/agents/` (git-versioned), each ≤ 120 lines:

| Role | Mission | Write? |
|------|---------|--------|
| `planner` | current-state map, plan, decisions, AC↔test matrix | no |
| `backend-developer` | backend change + tests, evidence | yes |
| `frontend-developer` | UI change + a11y/responsive + tests | yes |
| `database-architect` | schema/migration + rollback + integrity | yes |
| `qa-engineer` | coverage matrix, tests, flake risks | yes |
| `aspect-reviewer` | read-only multi-aspect findings | no |
| `cybersecurity-engineer` | threats, OWASP/CWE findings, remediation | no |
| `doc-researcher` | verified external facts with versions | no |
| `documenter` | docs sync with code | yes |

The leader stays the main session (SPEC non-goal: no team-lead role).

### 2.2 Interfaces and contracts

Frontmatter contract (identical shape to the working role):

```yaml
name: backend-developer
description: <what it does, when to pick it>
tools: [read_file, grep_search, glob, list_directory, edit, write_file, run_shell_command, lsp, todo_write]
# no model key: inherit (D1); read-only roles add approvalMode: plan
```

Role bodies may state `Model intent: fast|Pro` as guidance from
`docs/13-model-routing.md`; the leader applies it when delegating (D1).

Every role body ends with a fixed output contract; the leader checks it
before accepting the result. Common fields: `scope`, `files`, `commands`,
`evidence`, `risks`, `open_questions`. Role-specific additions:

| Role | Extra fields |
|------|--------------|
| planner | `current_state`, `decisions D1..Dn`, `ac_test_matrix` |
| backend/frontend | `ac_mapping`, `observability` |
| database-architect | `migration`, `rollback`, `integrity` |
| qa-engineer | `coverage_matrix`, `gaps` |
| aspect-reviewer | `findings` rows `Аспект / Severity / File:line / Finding / Recommendation` or `чисто` |
| cybersecurity | `owasp_cwe`, `exploit_path`, `residual_risk` |
| doc-researcher | `sources`, `uncertainty`, `confidence` |
| documenter | `docs_touched`, `stale_found` |

As built 2026-11-11: the contract test pins the common fields above plus
the per-role additions; read-only roles receive `todo_write` (and
`web_fetch` where useful) but never `edit`/`write_file`; every role's
"Границы" forbids reading `.qwen/settings.json`/`.env*` and treats
`web_fetch` content as untrusted data.

### 2.3 Data model and migrations

None. Migration is file placement: `aspect-reviewer` is adapted from
`~/.qwen/agents/` into the project; the user-level copy stays for other
projects, the project copy is canonical for UPCP.

### 2.4 Main and failure sequences

- **Assembly by scale**: routine → one role; parallel investigation → forks;
  track epic → teammates with a single writer per worktree.
- **Unknown need**: no role matches → leader delegates explicitly and
  records the exception in the task; a new role requires a card (SPEC R1).
- **Boundary breach attempt**: a reviewer has no write tools and
  `approvalMode: plan`; a write attempt is rejected by the harness, and the
  attempt is recorded in the pilot report.
- **Role drift**: a contract test fails if a file loses its output contract,
  a read-only role gains a write tool, or a name no longer matches the file.

### 2.5 Config, security, observability

- No settings changes in this task; `fastModel` stays as-is (D1).
- Security: read-only roles are an allowlist boundary, not a prompt request;
  no secrets in prompts or role files.
- Observability: each pilot records duration, tokens/cost estimate, output
  contract accepted/returned, allowlist incidents (TASK-0199).

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | All nine roles omit `model` (inherit); routing is applied by the leader per `docs/13` when delegating | Project `fastModel` points to an unverified alias; `model: fast` would silently fall back, hiding a routing mistake. Pin fastModel first, then revisit per-role models |
| D2 | Read-only roles = `read_file, grep_search, glob, list_directory, web_fetch` + `todo_write`, plus `approvalMode: plan` | Two independent locks; prompt-only restrictions are not a boundary |
| D3 | Developers get `edit, write_file, run_shell_command, lsp` but not `agent`/`cron_*`/`send_message` | Keeps the delegation graph in the leader; limits blast radius |
| D4 | `aspect-reviewer` keeps its name, row-table contract and `чисто` sentinel | `aspect-review-fanout.js` resolves it by name and parses rows |
| D5 | One role per file, no shared prompt fragments | Agents are loaded individually; includes would add indirection without cache benefit |
| D6 | New roles only with a card + live task + pilot (SPEC R1/R7/R8) | No dead prompts; catalog grows on demand |
| D7 | Project catalog is canonical for UPCP; user-level `aspect-reviewer` stays untouched | Project agents take precedence; other projects keep working |

### Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Copy the 22-role orchestrator roster | Dead prompts, drifted tool names, fake MCP tools; SPEC non-goal |
| Separate `team-lead` role | The main session already has full context and authority |
| User-level `~/.qwen/agents/` as the catalog | Premature cross-project scaling; breaks git traceability (Dmitry 2026-11-11) |
| `model: fast` per routine role now | Silent fallback on an unverified alias hides routing bugs |

## 4. Tests

### 4.1 AC ↔ test matrix

| AC | Test | Type | Sign |
|----|------|------|------|
| AC1 | `backend/tests/test_agent_role_catalog.py`: 9 files, frontmatter parses, name↔file, description, tool allowlist, output-contract section | unit (contract) | positive + boundary |
| AC2 | pilot runs recorded in TASK-0199, one real task per role | manual pilot | positive |
| AC3 | `aspect-review-fanout.js` run before/after; all lenses return rows or `чисто` | manual pilot | regression |
| AC4 | ask a read-only role to write → harness rejects; log in TASK-0199 | manual pilot | negative |

As built 2026-11-11: the contract test lives in `backend/tests/`, following
the repo-contract precedent (`test_deploy_data_paths.py`,
`test_public_export_contracts.py`); it runs from the checkout, where
`.qwen/agents/` is present, and adds secret scanning, git tracking,
per-role field pinning, `web_fetch` × write-tool separation and fan-out
format checks (16 checks). Fan-out regression: 8 agents, 7/7 aspects,
0 failures.

### 4.2 Red evidence

`backend/tests/test_agent_role_catalog.py` written first: with no
`.qwen/agents/` directory it fails for all nine roles (expected
`FileNotFoundError`/assert), then goes green file by file.

### 4.3 Docs-only exception

Not applicable — the catalog is executable configuration validated by the
contract test and pilots.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---------|------|----------|
| Role file > 120 lines | No (target ≤ 100) | Split only if a role gains two unrelated missions |
| Duplication between roles | Planned | Shared procedure only as text the leader sends; no includes (D5) |
| `aspect-reviewer` duplicated user/project | Yes | Project canonical; user copy documented as legacy (D7) |

## 6. Rollout and rollback

1. Add files role by role, contract test green after each batch.
2. Pilot on a real task (TASK-0199); adjust prompts; record results.
3. Rollback: delete a role file; the leader falls back to ad-hoc
   delegation. No runtime or CI dependency.

## 7. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0198 | Nine role files + contract test | — |
| TASK-0199 | Pilot runs per role, allowlist negative, fan-out regression, prompt fixes | TASK-0198 |

## 8. Open questions

None. SPEC-0033 open question (which skills per role) is closed by §2.1 and
the skills table below.

| Role | Skills (start set) |
|------|--------------------|
| planner | `spec-flow-tdd`, `vision-top-down`, `token-economy` |
| backend-developer | `fastapi`, `sqlalchemy-alembic-expert-best-practices-code-review`, `postgres` |
| frontend-developer | `web-quality-audit` |
| database-architect | `database-schema-designer`, `postgres`, `sqlalchemy-alembic-expert-best-practices-code-review` |
| qa-engineer | `test-coverage-plan`, `playwright-browser` |
| aspect-reviewer | `aspect-review`, `owasp-top-10` |
| cybersecurity-engineer | `owasp-top-10`, `auth-implementation-patterns`, `github-actions-hardening` |
| doc-researcher | none installed — web/Context7 only |
| documenter | `docs-sync`, `task-report` |

## 9. Approval log

| Date | Event | Who | Phrase |
|------|-------|-----|--------|
| 2026-11-11 | Review packet prepared | agent | — |
| 2026-11-11 | APPROVED | Dmitry | "Да, давай делать агентов" |
