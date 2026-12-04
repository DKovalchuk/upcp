# Merge Batches — Logical Groups of MRs Before develop

> Process rules: `AGENTS.md` §4.2, `docs/10-git-conventions.md`.
> CI tiers: `docs/ops/ci-quality-gates.md` §1.
> Updated: 2026-11-08.

## 1. Why

`develop` runs the heavy pipeline: `quality:gate` (up to 1h30), `build`,
`deploy:dev`. Merging MRs one by one runs that pipeline once per MR. A
batch merges 2–5 logically related MRs through one integration branch, so
one heavy pipeline and one deploy serve the whole batch.

## 2. When to batch

Batch when **all** are true:

- 2–5 MRs, each approved by Dmitry and green on its own MR pipeline;
- one spec/feature area or a dependent task chain;
- the group can be explained in one sentence;
- the batch will be ready within 48 hours;
- no hotfix, security incident, rollback, or unrelated "while we are here"
  change.

A slice-MR from `track/<epic>` is a normal member once its `promote:slice`
gate is played (`docs/ops/branch-tracks.md`, SPEC-0032).

Do not batch:

- a single ready MR (merge it directly);
- unrelated areas just to save a pipeline;
- hotfix, security incident, rollback;
- a change that must be observed alone in `develop` (unless Dmitry
  explicitly agrees to include it);
- MRs with unresolved conflicts or open review threads.

## 3. Limits

| Limit | Value |
|-------|-------|
| Members | 2–5 MRs |
| Scope | one spec/feature area or a dependent task chain |
| Lifetime | ≤ 48 hours from batch branch creation to merge |
| Batch branches per area | 1 (disjoint areas may run in parallel) |
| New commits after freeze | conflict resolution only |

## 4. Roles

- **Batch owner** — one person/agent: creates the branch and batch MR,
  retargets members, freezes, verifies, records the journal entry.
- **Member authors** — keep their MR green and fix conflicts in their own
  branch.
- **Dmitry** — approves each member MR (Design Gate) and the batch
  composition.

## 5. Flow

### 5.1 Select and order

List 2–5 approved MRs, their tasks/specs, and the dependency order. Write
the one-sentence rationale. Check that files do not overlap; if they do,
resolve conflicts before starting the batch or split it.

### 5.2 Create the batch branch and draft MR

```bash
git fetch origin
git switch -c batch/<area>-<slug> origin/develop
git push -u origin batch/<area>-<slug>
```

Open a **draft** MR `batch/<area>-<slug> → develop`:

- title: `batch(<area>): <summary> [BATCH-YYYYMMDD-<slug>]`;
- description: `docs/templates/BATCH-template.md`;
- keep it draft until the members are merged and the branch is frozen.

### 5.3 Retarget member MRs

In GitLab: member MR → Edit → change target branch to `batch/<area>-<slug>`.
The member pipeline re-runs against the batch base. If GitLab resets the
approval on retarget, Dmitry re-approves — the diff does not change.

### 5.4 Merge members in dependency order

Merge each member MR into the batch branch after its pipeline is green
(MWPS or a merge commit). If a member conflicts, resolve it in the member
branch, push, and rerun. Do not resolve substantive conflicts on the batch
branch.

### 5.5 Freeze

After the last member is merged, freeze the batch:

- no new commits except conflict resolution;
- record the freeze SHA in the batch MR;
- mark the batch MR ready for review.

### 5.6 Integrated check

The batch MR pipeline must be green on the freeze SHA: lint, typecheck,
unit, migrations, SAST. The heavy `quality:gate` does **not** run here; it
runs once on `develop` after the merge.

For risky batches (schema, auth/security, perf-sensitive), run the local
gate from `docs/ops/ci-quality-gates.md` §6 before merging. This is
recommended, not required.

### 5.7 Merge to develop

Merge the batch MR (MWPS or merge commit). This creates exactly **one**
develop pipeline: `quality:gate` → `build` → `deploy:dev`. Record the
pipeline ID/link in the batch MR.

### 5.8 Verify

- develop pipeline green (gate, build, deploy:dev);
- dev environment healthy and key flows work (`:3073`);
- if the gate fails — §7.

### 5.9 Cleanup and journal

- delete the batch and member branches (GitLab may auto-delete on merge —
  verify);
- close any leftover MRs with a link to the batch MR;
- add a row to the journal (§8);
- update `PROJECT_STATUS.md` when the batch closes a milestone or a
  significant set of tasks.

## 6. Batch MR description

Use `docs/templates/BATCH-template.md`. Required fields: area/spec,
rationale, develop baseline, members with MR/task/branch/status, merge
order, risks/migrations, rollback, freeze SHA, MR-tier pipeline, develop
pipeline after merge.

## 7. Failure and rollback

| Failure | Action |
|---------|--------|
| Member conflict | Resolve in the member branch; substantive fix goes through review |
| Batch MR pipeline red | Identify the member (remove/revert one at a time), fix or drop it, rerun |
| Develop gate red after merge | Bisect by member list; `git revert -m 1 <batch-merge-sha>` or fix forward with a follow-up MR; record the culprit in the journal |
| One member must be removed after merge | Revert the batch merge, re-merge without the member, rerun the gate |
| Batch older than 48h | Merge `origin/develop` into the batch (preserve member merge commits), rerun; otherwise dissolve and merge members individually |

Rollback of the whole batch is one revert of the batch merge commit. If a
single member is the culprit, reverting the whole batch and re-merging the
rest is the simplest safe path.

## 8. Journal and metrics

Every batch gets a row:

| Batch ID | Date | Area/Spec | Members | Batch MR | Freeze SHA | Develop pipeline | Result | Notes |
|----------|------|-----------|---------|----------|------------|------------------|--------|-------|
| BATCH-20261112-dev-infra-hardening | 2026-11-13 | dev-infra backlog: SPEC-0030 / 0032 / 0033 | !147 (TASK-0202), !148 (TASK-0205), !149 (TASK-0192), !150 (TASK-0204) | !151 | `4a85ebd` | #659 success (16 jobs: quality:gate, build, deploy:dev, docs:contracts, kb:eval) | merged `e628788` | pilot 1/2; merge ran with the owner session (`GITLAB_HOST=gitlab.local:8929`) — protected `develop` needs Maintainer (TASK-0202 H1); dev `:3073` `/health` ok, root 200 |

Metrics for the retrospective (TASK-0195):

- develop pipelines before/after batching;
- `quality:gate` duration per batch;
- failures per batch and culprit member;
- batch lifetime (creation → merge);
- number of rebases/merges from develop.

## 9. Example (illustrative)

Two approved docs MRs for one spec:

```text
BATCH-20261108-design-gate
members: !124 (TASK-0190), !125 (TASK-0191)
batch: batch/design-gate-docs
flow: retarget !124/!125 → batch → merge → freeze → green MR pipeline
→ batch MR → develop → one quality:gate + deploy:dev
journal: develop pipeline #582 success, dev healthy
```

## 10. Rollout

The process applies from the next logical set of MRs. The first two
batches are the pilot; TASK-0195 reviews whether the limits (2–5, 48h)
hold and whether the develop pipeline count actually drops.
