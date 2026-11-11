# Git Conventions

## Branching strategy

All work is done on **feature branches** derived from `develop`.

```text
main          ← production-ready releases only
  └── develop ← integration branch, merge target for all features
        ├── feature/TASK-0001-scaffold-health
        ├── feature/TASK-0002-next-task
        └── fix/TASK-0012-some-bug
```

Flow:

1. Create a feature branch from `develop`.
2. Make meaningful, atomic commits.
3. When the feature is complete and tests pass, merge back into `develop` with `--no-ff`.
4. Delete the feature branch after merge.

Rules:

- **Never commit directly to `main` or `develop`.**
- Every commit must be meaningful — one logical change per commit.
- Feature branches use `--no-ff` merge to preserve history.

## Branch naming

```text
task/UPC-<task_number>-short-slug
feature/UPC-F<feature_number>-short-slug
fix/UPC-<task_number>-short-slug
docs/UPC-<task_number>-short-slug
chore/UPC-<task_number>-short-slug
batch/<area>-short-slug
track/<epic-slug>
spike/<topic-slug>
```

Examples:

```text
task/UPC-1-scaffold-health
feature/UPC-F1-bootstrap
fix/UPC-12-health-timeout
batch/design-gate-docs
track/agent-memory
spike/context7-evaluation
```

## Batch merges

Merge to `develop` in logical batches of 2–5 approved MRs from one
spec/feature area (or a dependent task chain) to run one heavy develop
pipeline per batch. Full process: `docs/ops/merge-batches.md`.

Flow:

```text
develop
→ batch/<area>-<slug>
→ draft batch MR → develop
→ member MRs retargeted to the batch
→ merge members in dependency order
→ freeze → green MR-tier pipeline
→ merge batch MR → develop (one quality:gate + build + deploy:dev)
```

Rules:

- each member MR keeps its own approval and green MR pipeline;
- retarget member MRs to the batch branch; if GitLab resets approval on
  retarget, Dmitry re-approves (the diff does not change);
- only conflict resolutions go on the batch branch; substantive fixes go
  to the member branch;
- the batch MR lists members, order, risks and rollback
  (`docs/templates/BATCH-template.md`);
- batch lifetime ≤ 48h; otherwise rebase on `develop` and rerun, or
  dissolve the batch;
- do not batch hotfixes, security incidents, rollbacks, or unrelated work;
- record the batch in `docs/ops/merge-batches.md` after merge.

## Track and spike branches

Long work must not hide in a feature branch for weeks: `track/<epic-slug>`
lives for weeks and returns via small slice MRs; `spike/<topic-slug>` is a
throwaway branch outside promotion. `track/*` syncs `develop → track` every
1–2 days, gets a blocking `sync:check` and a manual `promote:slice` before
the owner merges; `spike/*` needs a time-box in the task, is
knowledge-first and is deleted afterwards. Full process:
`docs/ops/branch-tracks.md` (SPEC-0032).

## Commit format

```text
<type>(<scope>): <summary> [UPC-<task_number>]
```

Examples:

```text
chore(repo): scaffold project [UPC-1]
test(health): add health smoke test [UPC-1]
feat(health): add health endpoint [UPC-1]
docs(agents): clarify token economy [UPC-1]
```

## Rules

- one task per branch where practical;
- one logical change per commit;
- no secrets in commits;
- no generated artifacts in commits;
- do not push automatically unless explicitly allowed;
- do not modify remote project repositories from UPCP runtime.
