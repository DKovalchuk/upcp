# SPEC-XXXX — <short name>

**Status:** draft | design | review | approved | implementing | done
**Created:** YYYY-MM-DD
**Owner:** Dmitry
**Source:** <request, incident, audit, metric, vision doc>
**Vision:** <parent vision/epic link, if any>
**Design:** `design/DESIGN-XXXX-<slug>.md`
**Tasks:** TASK-XXXX, TASK-XXXX

> Agent reading guide: section numbers are stable — cross-reference as
> §4 / R3 / AC2 / TS2 (§ = section, R = requirement, AC = acceptance
> criterion, TS = test in §8, D = decision). Never renumber IDs after
> review; retire with `~~strikethrough~~` instead. Keep the whole spec
> ≤ 250 lines; push depth into the DESIGN doc, not into prose here.

## 1. Problem

State the problem with evidence: incident, log, metric, failing test, or
reproduction. No assumptions.

| # | Problem | Evidence | Consequence |
|---|---------|----------|-------------|
| 1 | | | |

## 2. Goal

Measurable outcomes (what changes for the user or the system). Number them
G1..Gn when there are several.

## 3. Non-goals

What is explicitly out of scope — what must NOT change.

## 4. Methods

How the goals are achieved: approaches, strategies, key techniques — one
short subsection per method, with a one-line rationale each. Alternatives
considered and rejected belong here as one-liners with the deciding factor;
full decision records (`D1..Dn`) live in the DESIGN doc.

## 5. Architecture and design

Components, data/control flow in plain language, interfaces and contracts
between parts. Code snippets only as contracts (≤ 10 lines). Text diagrams
are welcome. Depth beyond contracts → DESIGN doc.

## 6. Requirements (Given/When/Then)

- **R1.** Given <condition>, When <action>, Then <observable result>.
- **R2.** ...

Positive, negative, and boundary behavior each covered. Cross-reference
affected AC in the same line where natural: `→ AC1`.

## 7. Acceptance criteria

- **AC1.** Given ..., When ..., Then ...
- **AC2.** ...

Each AC must be verifiable by a test, command, or artifact — name it.

## 8. Testing and verification

How we prove the solution fully works:

- **Test matrix:** AC ↔ level (unit / integration / e2e / CI-check /
  manual pilot) as a table; every AC mapped, gaps explained.
- **Red evidence:** the failing test (or config check) that exists first,
  per TDD — file path + expected failure. `n/a — verification plan` only
  for non-code work, with the plan named.
- **Verification commands/artifacts:** exact commands, endpoints, or
  artifacts a reviewer runs to reproduce the green result.
- **Observability:** logs/metrics/traces/health checks required to operate
  or debug the change (skip only if truly none, and say why).

## 9. Practices

What the team does differently after this lands: process rules, docs to
update, cadences, ownership, follow-ups. Each with its home document.

## 10. Token economy and efficiency

Include when the spec affects agent/LLM work or adds per-run cost. How
cost stays proportional: context packs, progressive disclosure, stable
cache prefixes, model routing, caps/limits. Never at the cost of
correctness — reference `docs/07-token-economy.md`.

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| | | |

## 12. Definition of Done

- [ ] AC satisfied with evidence.
- [ ] Design approved before production code.
- [ ] Tests green at the levels required by §8.
- [ ] Lint/type check green where configured.
- [ ] Docs, `PROJECT_STATUS.md`, task status updated.
- [ ] No secrets introduced.
- [ ] Multi-factor analysis performed (AGENTS.md §12).
- [ ] Refactoring decision recorded.

## 13. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-XXXX | | — |

## Design gate

- Level: micro | standard | feature
- Design: `design/DESIGN-XXXX-<slug>.md` (or micro-design in the task)
- Red evidence: <test/file> — N failed (log) | n/a — verification plan
- Open questions: 0
- Review: Dmitry YYYY-MM-DD — Q1–Qn answered
- Approved: Dmitry YYYY-MM-DD — "<phrase>" (only Dmitry)
- Approved scope: —
- Reopen: material change → `REOPENED` + new approval
