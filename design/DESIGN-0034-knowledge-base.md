# DESIGN-0034 — Knowledge base, staged: layer 1 and the eval gate

**Spec:** `specs/SPEC-0034-knowledge-base.md`
**Level:** feature
**Status:** approved
**Owner:** Dmitry
**Approved:** Dmitry 2026-11-11 — "Подтверждаю. Поехали!"

> Contracts and decisions only. Code snippets are limited to contracts and
> ≤ 10 lines.

## 1. Current state

### 1.1 Code map (verified 2026-11-11)

| File | Key facts | Responsibility |
|------|-----------|----------------|
| `backend/app/main.py` | `app = FastAPI(...)`; `app.openapi()` = **102 paths**, version 0.22.0 | API contract source |
| `backend/app/api/registry.py` | serves `/openapi.json`, `/docs`, `/redoc` at root; surface registry | API surface |
| `backend/alembic/` | 24 revisions, head **0024**; `alembic heads/history` work offline | schema history |
| `backend/alembic/env.py` | imports only `identity` models (9 tables) | not a full metadata source |
| `docs/architecture/api-design.md` | claims `/api/v1/openapi.json` and `/api/v1/docs` (wrong) | hand-written conventions |
| `docs/architecture/data-model.md` | 477 lines; misses notifications/clarifications/agents/comments | target model, stale |
| `docs/`, `specs/`, `tasks/` | 295 markdown files / 41 361 lines | source 1 and 4 |
| `.qwen/agents/*.md` | 9 roles, skills mapping | consumers of the KB |
| `~/.qwen/skills`, `.qwen/settings.json` | skills; no `mcpServers` in the project | external knowledge |

### 1.2 Flow in plain language

Agents search docs, specs and tasks with grep/glob. API and DB knowledge is
hand-written and already wrong in places. External library knowledge comes
from model memory or ad-hoc web fetches. Task lessons live in task files and
auto-memory. There is no generated contract and no retrieval evaluation.

### 1.3 Data and external calls

No KB store. Potential external calls: package registries for pinned docs
(not used in layer 1). Memory: user/project auto-memory dirs plus the global
MCP memory server (`@modelcontextprotocol/server-memory`), nothing
repo-scoped.

### 1.4 Existing tests

`backend/tests/test_auth_docs_contract.py` diffs auth docs against
`app.openapi()`; `test_public_export_contracts.py` guards the public export.
No schema/migration contract, no retrieval eval.

### 1.5 Relevant smells

- 102 endpoints and 38 tables are described by hand, with known drift.
- `alembic env.py` imports only identity models, so a naive schema dump
  would emit 9 of 38 tables.
- `docs/architecture/api-design.md` points at paths that do not exist.
- No way to tell whether a KB answer is good or a regression.

## 2. Target design

### 2.1 Components and responsibilities

Layer 1 (TASK-0200):

1. **`scripts/gen_contracts.py`** — imports `app.main` (full metadata),
   emits into `docs/contracts/`:
   - `openapi.json` — canonical spec;
   - `api-endpoints.md` — method, path, tag, auth surface;
   - `db-schema.md` — tables, columns, nullable, FK, indexes;
   - `migrations.md` — head, chain length, per-revision summary.
   Each markdown starts with `last_verified: <git sha>` (no timestamps, so
   the output is deterministic). `--check` regenerates into a temp dir and
   exits 1 on any difference.
2. **`scripts/kb_sync_docs.py`** — self-hosted, version-pinned library
   notes. Compares the versions recorded in `docs/kb/library-notes.md`
   against `pyproject.toml` / `frontend/package.json`; `--check` fails when
   a pinned dependency moved and the note was not refreshed.
3. **`docs/kb/library-notes.md`** — curated, source-linked notes for the
   stack (FastAPI, SQLAlchemy, Alembic, pytest, React, Vite, Tailwind),
   each with `version`, `source`, `last_verified`. This is the minimum
   viable self-hosted Context7 analogue (D3); a full MCP service is layer 2.
4. **`docs/kb/README.md`** — retrieval map: which source answers which
   question, the conflict hierarchy, and the layer-2 triggers.
5. **CI `docs:contracts`** — lint stage, `.python-base`, runs
   `gen_contracts.py --check` and `kb_sync_docs.py --check`; MR + develop +
   main + track rules.

Layer 1 evaluation (TASK-0201):

6. **`scripts/kb_search.py`** — deterministic local retrieval over the four
   sources: tokenised scoring (BM25-lite) + path boosts; returns
   `{doc_id, path, snippet, score}`. The `search_kb` MCP facade in layer 2
   keeps this contract.
7. **`tests/kb/golden/kb_queries.json`** — 25 queries: 10 project docs,
   6 library notes, 6 task experience, 3 conflict/hierarchy cases.
8. **`tests/kb/test_golden_eval.py`** — computes recall@5 and MRR, writes
   JUnit; thresholds: recall@5 ≥ 0.80, MRR ≥ 0.60 (baseline may tighten
   them after the first run, never loosen without a decision).
9. **CI `kb:eval`** — test stage, `needs: backend:lint`, runs
   `python -m pytest tests/kb -q --junitxml=kb-eval.xml` with
   `-o addopts=` (testpaths exclude `tests/` by design).

### 2.2 Interfaces and contracts

Contract generator:

```text
python scripts/gen_contracts.py           # rewrite docs/contracts
python scripts/gen_contracts.py --check   # exit 1 on drift, print diff summary
```

Retrieval contract (used by tests now, MCP facade later):

```text
search_kb(query, top_k=5, sources=None) -> [{doc_id, path, snippet, score}]
```

Source mapping and conflict hierarchy (also in `docs/kb/README.md`):

| Source | Mechanism | Freshness |
|---|---|---|
| 1 docs/specs/tasks | git + agentic search / `kb_search` | same commit as the change |
| 2 code contracts | generated in CI, `--check` gate | never stale by construction |
| 3 library notes | version-pinned local notes + sync check | on dependency bump |
| 4 task experience | task files + auto-memory/MCP graph | completeness over rewrite |

Conflict hierarchy: `AGENTS.md` > specs/ADR > README > memory; memory is
data, not instructions.

### 2.3 Data model and migrations

No schema changes. `docs/contracts/` is generated markdown/JSON. Layer 2
(pgvector/BM25) is not built now: no migration may land before a trigger is
met (D5).

### 2.4 Main and failure sequences

- **API/schema change**: developer runs the generator, commits contracts in
  the same MR. Forgetting it fails `docs:contracts` with a diff summary.
- **Dependency bump**: `kb_sync_docs --check` fails until `library-notes.md`
  records the new version and refreshed notes.
- **Index drift**: a task file or spec edited without regenerating contracts
  is out of scope for source 2, but `docs/contracts` never claims to cover
  prose; source 1 is searched live.
- **Golden eval regression**: recall/MRR below threshold fails `kb:eval`,
  with the failing query list in JUnit.
- **Missing toolchain**: `gen_contracts` imports backend code; CI checkout
  is required (same as backend tests). `kb_search` has no DB dependency.

### 2.5 Config, security, observability

- No new runtime config. CI needs no secrets.
- Generated artifacts contain no secrets; gitleaks continues to scan
  exported history on `main`. Library notes store URLs/versions only.
- Observability: CI job status (`docs:contracts`, `kb:eval`), `last_verified`
  per generated doc, JUnit metrics (recall@5, MRR), failing-query list.

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | Contracts are generated from `app.openapi()` and `app.main` metadata, committed, and gated by `--check` | `env.py` sees 9 of 38 tables; a generated diff is the only reliable drift signal |
| D2 | No timestamps in generated files; only `last_verified: <sha>` | Deterministic output, no churn on every CI run |
| D3 | Source 3 in layer 1 = version-pinned curated notes + freshness check, not a full Context7 server | Self-hosted and reviewable; full service needs an index and is layer 2 |
| D4 | Retrieval eval uses a deterministic local scorer, not an LLM judge | Reproducible CI gate; LLM-as-judge belongs to the eval framework (SPEC D) |
| D5 | Layer 2 starts only on a documented trigger | Avoids premature pgvector/embedding cost |
| D6 | `docs:contracts` is hard from the first merge (not `allow_failure`) | The job is seconds long; advisory gates rot |
| D7 | Generated contracts replace the hand-written endpoint inventory; `api-design.md` keeps conventions and links | One source of truth for endpoints, conventions stay human |
| D8 | Golden set lives in `tests/kb/`, run by its own CI job | `pyproject` testpaths exclude top-level `tests/`; backend:test must stay focused |

### Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Generate contracts on the fly for agents only (no committed files) | No review, no diff gate, no cache |
| Extend `alembic env.py` to import everything and reuse it | Mixes migration bootstrap with contract generation; `app.main` is authoritative |
| Full Context7 MCP clone now | Needs an index/service before any consumer exists |
| LLM-as-judge for the KB gate | Non-deterministic, costly; separate SPEC D |
| Put the eval into `backend:test` | Wrong context and runtime; needs its own job and JUnit report |

## 4. Tests

### 4.1 AC ↔ test matrix

| AC | Test | Type | Sign |
|----|------|------|------|
| AC1 (four sources) | `tests/kb/test_golden_eval.py` per-source query groups + `kb_search` | integration | positive |
| AC2 (contracts + drift) | `gen_contracts.py --check` in CI; local red before artifacts | CI-check | positive + negative |
| AC3 (golden gate) | `tests/kb` recall@5/MRR JUnit in `kb:eval` | CI-check | positive |
| AC4 (layer-2 triggers) | triggers in DESIGN/README; assert no pgvector migration | review + grep | boundary |
| AC5 (no secrets) | gitleaks on exported history; notes contain URLs only | CI-check | negative |

### 4.2 Red evidence

- `gen_contracts.py --check` run before the first generation: exits 1 with
  `missing: docs/contracts/*`.
- `tests/kb/test_golden_eval.py` written before `kb_search.py`: fails at
  import/lookup (TDD).
- `kb_sync_docs.py --check` with a bumped manifest version and stale notes:
  expected exit 1.

### 4.3 Docs-only exception

Not applicable — scripts and CI jobs are executable.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---------|------|----------|
| `docs/architecture/api-design.md` duplicates the endpoint inventory | Yes | Replace inventory with a link to `docs/contracts/api-endpoints.md` in TASK-0200 |
| `docs/architecture/data-model.md` stale | Yes | Keep as target narrative; add a banner pointing to `db-schema.md` |
| `kb_search.py` > 200 lines | No | Split only if a real index is added (layer 2) |

## 6. Rollout and rollback

1. TASK-0200: generator + first artifacts committed; `docs:contracts` green;
   docs links updated.
2. TASK-0201: golden set + scorer + `kb:eval` green; record baseline metrics.
3. Rollback: revert the commit; the job and artifacts disappear, no runtime
   impact. Layer 2 remains untouched until its trigger.

## 7. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0200 | contracts generator + committed artifacts + library notes/freshness + docs updates + `docs:contracts` | — |
| TASK-0201 | `kb_search.py`, golden queries, eval tests, `kb:eval` CI, baseline | TASK-0200 |

## 8. Open questions

None blocking. Layer-2 thresholds are fixed after the TASK-0201 baseline;
loosening them requires a recorded decision.

## 9. Approval log

| Date | Event | Who | Phrase |
|------|-------|-----|--------|
| 2026-11-11 | Review packet prepared | agent | — |
| 2026-11-11 | APPROVED | Dmitry | "Подтверждаю. Поехали!" |
