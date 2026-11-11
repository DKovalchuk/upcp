# Dev Infrastructure Vision — AI-Assisted Development Platform

Status: APPROVED
Approved: Dmitry 2026-11-10 — "Поехали!"
Created: 2026-11-10
Scope: development infrastructure and AI tooling (not product code)
Navigation: [Index](INDEX.md) · [Git conventions](10-git-conventions.md) · [Spec Flow](04-spec-flow.md) · [Model routing](13-model-routing.md)

---

## 1. Purpose and Mission

We develop UPCP with one human owner working alongside virtual teams of AI
agents. Several large features and research efforts must run **in parallel**
with mainstream product development, without slowing it down and without
compromising quality.

**Mission** — a development platform where teams of specialized AI agents are
assembled per task, work on parallel tracks under enforceable quality gates,
consult a shared knowledge base, and produce production-grade results
reproducibly — with the human owner focused on architecture, design approval,
and promotion gates.

Positioning (decided 2026-11-10): **hybrid, tools first** — the platform is
built as development tooling for our own work; proven patterns may later be
productized inside UPCP itself.

## 2. Usage Scenarios

**S1. Big feature on a track (weeks).** A large feature lives on `track/<epic>`
for weeks. An agent team (roles per task) works on it; completed vertical
slices merge to `develop` as small MRs; `develop` merges back into the track
every 1–2 days. Mainstream development is never blocked.

**S2. Research spike.** A research question gets a time-boxed experiment on
`spike/<topic>`. The primary output is knowledge: a report and lessons into the
knowledge base; any valuable code returns as clean slice MRs (never a big-bang
merge). The spike branch is disposable.

**S3. Routine agent work.** Day-to-day tasks — bugfixes, tests, docs, small
features — are delegated to role agents on short feature branches and land in
`develop` through the existing batch-merge flow. Fast path, unchanged.

**S4. Learning and knowledge accumulation.** Task outcomes, incident lessons,
and validated practices accumulate in the knowledge base and skills; new
agents and new tracks start smarter than the previous ones. Knowledge is
versioned alongside code.

## 3. Goals (measurable)

**G1. Parallel speed.** Multiple tracks run concurrently without merge hell:
track↔develop sync cadence ≤ 2 days, slices ≤ 1 batch, mainstream pipeline
duration does not grow with the number of active tracks.

**G2. Quality without regressions.** No known regression reaches `develop`:
automated gates (lint/test/quality) plus an eval suite (golden tasks) act as
CI gates; quality of output does not depend on whether a human or an agent
wrote the code.

**G3. Reproducibility.** Roles, workflows, and knowledge live as code in git.
Assembling a team and a process for a new track takes hours, not days; the
same task type with the same inputs yields comparable results measured
against an eval baseline.

## 4. Structure (derived from purpose, scenarios, goals)

Four subsystems, each traced to scenarios and goals:

### 4.1 Branch Graph & Promotion (CI)

*Drives S1, S2; serves G1, G2.*

The linear flow `feature → develop → main` stays as-is. Two branch types and a
promotion mechanism extend it:

- `track/<epic>` — long-lived feature tracks; mandatory `develop → track` sync
  every 1–2 days; return via small slice MRs;
- `spike/<topic>` — throwaway research branches outside the promotion graph;
  knowledge-first output;
- gates: automatic (lint/test/quality) + manual owner approval on promotion
  (`needs` + `when: manual` in GitLab CI) — CE primitives only: the instance
  is GitLab CE 19.2.4, so merge trains and deployment approvals are
  unavailable and not relied upon;
- drift protection: opportunistic sync-check on every track push and before
  every slice MR (GitLab runs on a laptop that is often off at night, so
  scheduled nightly jobs are unreliable by design).

### 4.2 Agent Teams (roles and workflows)

*Drives S1–S3; serves G1, G3.*

- specialist roles as code: `.qwen/agents/*.md` (system prompt + tool
  allowlist + model per [model routing](13-model-routing.md) + skills);
- role catalog (decided 2026-11-10: **lean, 9 roles**, each backed by real
  scenarios; new roles only on demand): `planner`, `backend-developer`,
  `frontend-developer`, `database-architect`, `qa-engineer`,
  `aspect-reviewer`, `cybersecurity-engineer`, `doc-researcher`,
  `documenter`;
- team assembly per task (decided 2026-11-10): the **main session acts as
  leader/orchestrator** — decomposes, assigns roles, collects results; no
  separate team-lead role. Three assembly forms by scale: single-role
  delegation (S3), fork agents (parallel investigations), team of teammates
  (S1 track epics);
- managed workflows: `.qwen/workflows/*.js` (phases, parallel, pipeline) for
  repeatable multi-agent processes — **after roles are proven by pilot runs**,
  not before;
- harness: **Qwen Code** primary (decided 2026-11-10); DeepSeek Harness —
  optional later spike, evaluated as a second backend.

### 4.3 Knowledge Base (KB)

*Drives S4; serves G2, G3.*

One mechanism per knowledge source — no single retrieval model fits all four
(decided 2026-11-10: staged rollout):

| Source | Mechanism | Freshness |
|---|---|---|
| Project docs (specs, ADRs, task outcomes) | markdown in git + agentic search | synced with code |
| Code & architecture knowledge | generated from code (OpenAPI, migrations) | never stale by construction |
| External best practices | Context7 MCP (versioned library docs) | follows dependency versions |
| Task experience (lessons, incidents) | append-only reports + memory/MCP graph | completeness over rewrite |

Stage 2 (when volume or natural-language queries demand it): hybrid
pgvector + BM25 over the existing Postgres, local embeddings, MCP facade.

### 4.4 Evaluation & Quality

*Drives G2; supports G3.*

- golden tasks (fixed inputs, expected outcomes) per role, workflow, and
  end-to-end scenario — three levels;
- rubric-based LLM-as-judge, calibrated against human samples;
- eval suite runs as a CI gate (regression threshold); agent execution traces
  feed the judge.

**Cross-cutting:** observability of agent work (traces, structured logs),
security (tool allowlists, sandboxed roles), token economy
([07-token-economy](07-token-economy.md)).

## 5. Boundaries

- This platform does **not** replace Spec Flow, TDD, or the Design Gate — it
  implements them at scale; all existing process rules remain in force.
- Internal tooling first; productization inside UPCP is a separate future
  decision, not a requirement of this vision.
- Single-repo scope (UPCP monorepo). Multi-repo and multi-human team support
  are out of scope for now.

## 6. Relationship to existing assets

Reused, not replaced: the linear flow and batch merges
([10-git-conventions](10-git-conventions.md)), current CI stages
(lint → test → quality → build → deploy), and working prototypes
(`aspect-reviewer` role, `aspect-review-fanout.js` workflow, orchestrator
extension roles).

## 7. Next steps — SPEC tracks (to be scheduled)

| Track | Content | Depends on |
|---|---|---|
| SPEC A | Branch graph & CI promotion gates (track/spike, gates, sync-check) | — |
| SPEC B | Agent roles catalog & team assembly (Qwen Code) | — |
| SPEC C | Knowledge base, staged (docs+agentic → pgvector hybrid) | — |
| SPEC D | Eval framework & golden tasks | B (roles), C (knowledge) |
| Spike | DeepSeek Harness evaluation (optional) | A–C in flight |
