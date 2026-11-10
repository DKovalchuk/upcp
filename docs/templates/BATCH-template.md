# BATCH-YYYYMMDD-<slug> — <summary>

**Area / spec:** `SPEC-XXXX` / feature name
**Rationale (one sentence):** why these MRs belong together
**Develop baseline:** `<sha>` (YYYY-MM-DD)
**Batch branch:** `batch/<area>-<slug>`
**Batch MR:** !<iid>
**Status:** draft | members-merged | frozen | gate-green | merged

## Members (merge order)

| # | MR | Task | Branch | Approved | MR pipeline |
|---|----|------|--------|----------|-------------|
| 1 | !123 | TASK-XXXX | `feature/...` | yes | green |
| 2 | !124 | TASK-XXXX | `fix/...` | yes | green |

## Why this batch

- one spec/feature area or a dependent task chain;
- 2–5 MRs; expected lifetime ≤ 48h;
- no hotfix/security incident/rollback.

## Risks / migrations

- schema/migration: none | <details + order>;
- auth/security: none | <details>;
- overlapping files: none | <resolution>;
- perf-sensitive: no | <local gate result>.

## Rollback

- Before merge: drop member N and rerun the batch pipeline.
- After merge: `git revert -m 1 <batch-merge-sha>`; or fix forward with a
  follow-up MR linked here.

## Freeze

- Freeze SHA: `<sha>`
- MR-tier pipeline: <link / status>
- Heavy gate: runs on `develop` after merge (by design, not on the batch)

## Develop pipeline after merge

- Pipeline: <link / status>
- Dev verification: `/health`, key flows on `:3073`

## Checklist

- [ ] all members approved by Dmitry;
- [ ] no open review threads;
- [ ] no unresolved conflicts;
- [ ] member MRs retargeted and merged in order;
- [ ] batch frozen (no new commits);
- [ ] batch MR pipeline green;
- [ ] rollback path written;
- [ ] journal row added to `docs/ops/merge-batches.md`.

## Notes

Anything the next batch owner should know.
