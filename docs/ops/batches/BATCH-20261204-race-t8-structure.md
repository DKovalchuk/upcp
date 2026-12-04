# BATCH-20261204-race-t8-structure — race contour: retention, ops, T8 fix, structure probe

**Area / spec:** `SPEC-0036` (race contour) — TASK-0340/0341/0342/0343
**Rationale (one sentence):** four approved race-lane tasks close the contour's
remaining operational and coverage gaps and share `tests/race/**`,
`docs/ops/race-taxonomy.md` and one line of `parallel/lanes.yaml`.
**Develop baseline:** `0bf178e8` (2026-12-04, includes TASK-0340 via !195)
**Batch branch:** `batch/race-contour-t8-structure`
**Batch MR:** opened as `!201` (see the MR link for the live number)
**Status:** frozen

## Members (merge order)

| # | MR | Task | Branch | Approved | MR pipeline |
|---|----|------|--------|----------|-------------|
| 1 | !196 | TASK-0341 | `feature/SPEC-0036-TASK-0341-contour-ops` | yes («Давай добивать остатки», блок «История + метрики + параллель») | green on its own base |
| 2 | !199 | TASK-0342 | `feature/SPEC-0036-TASK-0342-quality-t8` | yes (тот же выбор; фикс одобрен «Чинить сейчас») | green on its own base |
| 3 | !200 | TASK-0343 | `feature/SPEC-0036-TASK-0343-structure-t4` | yes (тот же выбор, блок «Покрытие») | green on its own base |

## Why this batch

- one area (race contour) with existing specs and one shared registry line;
- three MRs, well under the 2–5 / 48 h limits;
- no hotfix, security incident or rollback in the set.

## Risks / migrations

- schema/migration: none;
- auth/security: none (TASK-0342 changes a role-gated edge's *status* semantics,
  not the permission gate);
- overlapping files: `parallel/lanes.yaml` (`extra_tasks` union
  `[…340, 341, 342, 343]`), `tests/race/test_contour_contract.py` (all four new
  contract tests kept), `docs/ops/race-taxonomy.md` (14 probes, T4 ×5, T8 ×1) —
  resolved on this branch because they are textual unions of tests/docs, not
  substantive code;
- perf-sensitive: no (no runtime path changes besides `complete`).

## Verification on the batch branch

- `pytest tests/race tests/quality_gate -q -o pythonpath=.` — **237 passed**;
- `pytest backend/tests -q` — **1773 passed** (the TASK-0342 contract change);
- `python scripts/gen_contracts.py --check` — `contracts: OK (4 file(s))`;
- `python scripts/lane.py check` — batch branch carries no task id: warning
  only, as designed for `batch/*`.

## Rollback

- Before merge: drop member 3 (structure probe) or 2 (T8 fix) and rerun the
  batch pipeline — members are independent commits on the branch.
- After merge: `git revert -m 1 <batch-merge-sha>`; note that reverting the T8
  fix re-opens the acknowledged-transition loss in `POST /tasks/{id}/complete`.

## Freeze

- Freeze SHA: `1d925f4` + the taxonomy/contracts follow-up commit on top
- MR-tier pipeline: must be green; the heavy `quality:gate` runs once on
  `develop` after the merge (by design).
