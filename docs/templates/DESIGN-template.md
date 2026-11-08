# DESIGN-XXXX — <short name>

**Spec:** `specs/SPEC-XXXX-<slug>.md`
**Level:** feature
**Status:** draft | review | approved | reopened
**Owner:** Dmitry
**Approved:** —

> Contracts and decisions only. Do not paste the implementation that will be
> written later. Code snippets are limited to contracts and ≤ 10 lines.

## 1. Current state

### 1.1 Code map (verified against real files YYYY-MM-DD)

| File | Key symbols | Responsibility |
|------|-------------|----------------|
| `path/to/file.py` | `Class`, `function` | one line |

### 1.2 Flow in plain language

Entry point → layer → layer → data store. No code reading required.

### 1.3 Data and external calls

Tables/columns, cache keys and TTL, queues, external APIs.

### 1.4 Existing tests

Files and what they cover; known gaps.

### 1.5 Relevant smells

Layering violations, duplication, size, missing seams, cross-context imports.

## 2. Target design

### 2.1 Components and responsibilities

What changes, what stays, what is added or removed.

### 2.2 Interfaces and contracts

Function signatures, API endpoints, request/response, status and error codes,
invariants.

### 2.3 Data model and migrations

Schema changes, migration forward/backward, data backfill, rollback.

### 2.4 Main and failure sequences

Happy path and failure paths: timeouts, retries, partial failures, idempotency.

### 2.5 Config, security, observability

Env/flags; auth/authz, validation, secrets; logs, metrics, traces, alerts.

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | | |

### Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| | |

## 4. Tests

### 4.1 AC ↔ test matrix

| AC | Test | Type | Positive/negative/boundary |
|----|------|------|----------------------------|
| AC1 | `test_...` | unit | positive |

### 4.2 Red evidence

Failing test output (truncated). Red tests may be written before approval.

### 4.3 Docs-only exception

If there is no behavior change, replace red tests with a verification plan
(V1..Vn) and state why.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---------|------|----------|
| | | now / separate task / debt + deadline |

## 6. Rollout and rollback

Steps, feature flags, monitoring, rollback procedure.

## 7. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-XXXX | | — |

## 8. Open questions

None, or:

| # | Question | Owner | Due | Task |
|---|----------|-------|-----|------|
| | | | | |

## 9. Approval log

| Date | Event | Who | Phrase |
|------|-------|-----|--------|
| | Review | Dmitry | |
| | APPROVED | Dmitry | "<exact phrase>" |
