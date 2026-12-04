# DESIGN-0032 — Branch graph: track/spike branches, promote and sync gates

**Spec:** `specs/SPEC-0032-branch-graph.md`
**Level:** feature
**Status:** approved
**Owner:** Dmitry
**Approved:** Dmitry 2026-11-11 — "Хорошо, утверждаю!"

> Contracts and decisions only. Code snippets are limited to contracts and
> ≤ 10 lines.

## 1. Current state

### 1.1 Code map (verified against real files 2026-11-11)

| File | Key symbols / lines | Responsibility |
|------|---------------------|----------------|
| `.gitlab-ci.yml` | `stages` L17-22 | `lint → test → quality → build → deploy`; no `promote` |
| `.gitlab-ci.yml` | `workflow:rules` L25-32 | pipelines only for MR, `develop`, `main`, tags, schedule |
| `.gitlab-ci.yml` | `default` L34-38 | `tags: [laptop]`, `interruptible: true`, 30 min timeout |
| `.gitlab-ci.yml` | `variables` L41-45 | `GIT_DEPTH: "1"` — global for all jobs |
| `.gitlab-ci.yml` | `.retry-on-system-failure` L48-52 | hidden template, retry once |
| `.gitlab-ci.yml` | `.python-base` L58-70, `.frontend-base` L72-85 | toolchain templates |
| `.gitlab-ci.yml` | `backend:lint` L101-112, `backend:typecheck` L114-124 | lint stage |
| `.gitlab-ci.yml` | `frontend:lint` L126-139, `frontend:test` L207-233 | `changes: frontend/**` filters |
| `.gitlab-ci.yml` | `backend:test` L144-178 | needs lint+typecheck, postgres service, cobertura, `--cov-fail-under=85` |
| `.gitlab-ci.yml` | `backend:migrations` L180-205 | `alembic upgrade head` on empty DB |
| `.gitlab-ci.yml` | `quality:gate` L327-491 | only `develop` + schedule; 1 h 30 min; `resource_group` |
| `.gitlab-ci.yml` | `deploy:dev` L564-648, `deploy:stage` L650-710 | `develop` auto; `main` manual `allow_failure: false` |
| `docs/10-git-conventions.md` | L21-22 | no direct commits to `develop`/`main` |
| `docs/ops/merge-batches.md` | L33-34 | owner approves and merges |

### 1.2 Flow in plain language

A feature push produces **no pipeline** (workflow rules). Pushing an MR creates
an MR pipeline: lint/typecheck/test jobs only. Merging to `develop` runs the
heavy `quality:gate`, builds and `deploy:dev`. `main` runs builds, a manual
`deploy:stage`, and `publish:github`. There is no branch type for long work
and no gate between "MR is green" and "merge".

### 1.3 Data and external calls

No data store. CI variables and artifacts only; the runner is `laptop` and is
often offline at night. GitLab is CE 19.2.4 (no merge trains, no deployment
approvals).

### 1.4 Existing tests

No automated test covers `.gitlab-ci.yml`; verification today is GitLab CI
Lint plus real pipelines. Gap: nothing asserts that branch rules or job names
stay consistent.

### 1.5 Relevant smells

- `GIT_DEPTH: "1"` makes any history-based check impossible without a
  per-job override.
- Global `interruptible: true` cancels a played gate on the next push.
- `frontend:*` jobs use `changes:` — a backend-only MR may not create them, so
  `needs:` on them would break the pipeline.
- SPEC-0032 §5 named fictional jobs (`lint`, `test:backend`,
  `test:frontend`); real names are `backend:lint`, `backend:typecheck`,
  `backend:test`, `backend:migrations`, `frontend:lint`, `frontend:test`.

## 2. Target design

### 2.1 Components and responsibilities

Added to `.gitlab-ci.yml` only (no product code):

1. **Branch rules** — `workflow:rules` gains `track/*` and `spike/*`; job
   level rules are extended only on jobs a track pipeline needs.
2. **`promote` stage** — inserted after `quality`, before `build`.
3. **`sync:check`** — blocking freshness gate for MRs whose source is
   `track/*`.
4. **`sync:check:track`** — advisory check on every `track/*` push.
5. **`promote:slice`** — manual, non-interruptible gate in the MR pipeline.

A shared shell helper `scripts/ci/track-sync.sh` holds the algorithm; jobs
only call it, so the logic is testable locally.

### 2.2 Interfaces and contracts

Job contract (exact names; `needs` deliberately excludes frontend jobs):

```yaml
promote:slice:
  stage: promote
  needs: [sync:check, backend:lint, backend:typecheck, backend:test, backend:migrations]
  when: manual
  allow_failure: false
  interruptible: false
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event" &&
          $CI_MERGE_REQUEST_SOURCE_BRANCH_NAME =~ /^track\//
```

`sync:check` / `sync:check:track` placement:

```yaml
sync:check:        # stage lint, GIT_DEPTH: "0", rules: MR source track/*, blocking
sync:check:track:  # stage lint, GIT_DEPTH: "0", rules: push track/*, allow_failure: true
```

Contract:

- input: subject ref (`origin/$CI_MERGE_REQUEST_SOURCE_BRANCH_NAME` in MR
  pipelines — the MR HEAD is a synthetic merge commit and is always
  up-to-date; `HEAD` on track pushes), and a fresh `origin/develop`
  (job sets `GIT_DEPTH: "0"`);
- `BEHIND=$(git rev-list --count <ref>..origin/develop)`; `BEHIND == 0` →
  fresh, nothing to sync;
- `DRIFT_HOURS = now - oldest commit time in <ref>..origin/develop` — when
  the unsynchronised window started; `<= 48` → grace pass with a pending
  warning, `> 48` → gate fails;
- exit 0 prints `sync: ok age=0h behind=0` or
  `sync: pending age=<h>h behind=<n>`; exit 1 prints
  `sync: required age=<h>h behind=<n> — merge origin/develop into <branch>`;
- writes `track-sync.txt` artifact (30 days), no secrets.

`promote:slice` performs **no merge**: it re-runs the gate (fresh or within
the grace window) and exits 0.
The merge stays the owner's UI action (D3).

### 2.3 Data model and migrations

None.

### 2.4 Main and failure sequences

- **Track push**: workflow rule matches → lint+typecheck+test jobs run
  (`backend:*`; frontend jobs only when `frontend/**` changed) →
  `sync:check:track` advisory. A stale track shows a warning job, pipeline
  may stay green.
- **Slice MR** (`track/* → develop`): MR pipeline runs the same jobs +
  blocking `sync:check`; `promote:slice` is `blocked` until played. Green
  sync + tests → owner plays `promote` → owner merges. Red sync or tests →
  promote cannot be played (needs failed).
- **Stale boundary**: `DRIFT_HOURS = 48` passes (grace), `48.1` fails; a
  behind branch with a recent develop commit passes with a `pending`
  warning; `BEHIND == 0` always passes (nothing to sync).
- **Owner re-push after playing promote**: `interruptible: false` keeps the
  gate from being silently cancelled.
- **Spike push**: `spike/*` runs lint+typecheck only, no sync, no promote.
- **No auto-merge, no tokens** → a compromised runner cannot land code.

### 2.5 Config, security, observability

- New variables: none (no secrets). Per-job `GIT_DEPTH: "0"` only on sync
  jobs; global depth stays `1`.
- Security: promotion authority remains human; job scripts are read-only;
  no `CI_JOB_TOKEN` usage in new jobs.
- Observability: job names `sync:check`, `sync:check:track`,
  `promote:slice` are the single monitoring point; logs carry age/behind
  numbers; artifact `track-sync.txt` for post-mortems.
- Runner note (as built 2026-11-11): sync/promote jobs register
  `$CI_PROJECT_DIR` in git `safe.directory` — the job container UID differs
  from the checkout owner, and Git otherwise fails with exit 128 before any
  measurement.

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | Add `track/*` and `spike/*` to `workflow:rules`; track runs lint+typecheck+test, spike lint+typecheck only | Gives tracks the same automatic gates as MRs; spikes stay cheap and disposable |
| D2 | New stage `promote` between `quality` and `build` | Semantics first; ordering does not disturb develop/main pipelines (no promote jobs there) |
| D3 | `promote:slice` is gate-only (manual, non-interruptible); merge is the owner's UI action | No write token on the runner; CE has no merge trains; keeps audit in GitLab |
| D4 | `needs` = `sync:check` + backend jobs only, never frontend jobs | Frontend jobs are `changes:`-filtered and may not exist in a backend-only MR |
| D5 | Freshness = drift age of the oldest develop commit missing on the track ≤ 48 h, measured on the source-branch tip in MR pipelines; sync jobs use `GIT_DEPTH: "0"` | Merge-base age falsely reddens a quiet develop right after a sync; `GIT_DEPTH: 1` cannot compute history; MR HEAD is a synthetic merge and would always pass |
| D6 | Blocking on MR, advisory on track push | R8 mandates blocking before promotion; push-time nagging must not redden a track for work in progress |
| D7 | Stale track > 1 week: no auto-abandon; sync-check message names the remedy, owner decides; weekly track review stays the process | Automation cannot judge whether an epic is alive; R10 is the minimum |
| D8 | `origin/develop` is the only freshness source; local `develop` is ignored | The runner must measure what GitLab will merge into |

### Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Auto-merge in the promote job via API token | Write token on a laptop runner; worse audit than the MR UI |
| Rebase `develop → track` | Rewrites track commits, loses traceability (same reason as batch merges) |
| Nightly scheduled sync-check | Runner is a laptop, often off at night — G5/R9 |
| Blocking sync on every track push | A track with 3 days of work would be permanently red; promote is the gate |
| `needs` on `frontend:test` | Job may not be created because of `changes:` filters |

## 4. Tests

### 4.1 AC ↔ test matrix

| AC | Verification | Type | Sign |
|----|--------------|------|------|
| AC1 | V1 GitLab CI Lint API on the new config | CI-check | positive |
| AC2 | V2 pilot `track/pilot-*`: push pipeline + manual promote | integration | positive |
| AC3 | V3 negative pilot: unsynced track → `sync:check` red, promote blocked | integration | negative |
| AC4 | V4 `docs/10-git-conventions.md` review + INDEX line | CI-check (docs) | positive |
| AC5 | V5 spike demo: report in task, branch deleted, no full merge | manual pilot | positive |
| AC6 | V6 diff audit: only `needs`/`when: manual`/workflow rules; no new scheduled jobs | CI-check (diff) | boundary |
| AC7 | V7 diff audit: mainstream rules unchanged; develop pipeline unaffected | CI-check (diff) | negative/regression |

### 4.2 Red evidence

n/a — verification plan (CI-configuration change, not product code). Plan
V1–V7 above; each has an observable artifact. The locally runnable part of
the algorithm (`scripts/ci/track-sync.sh`) gets a shell-level self-check:
`TRACK_SYNC_TEST=1 scripts/ci/track-sync.sh --self-test` with synthetic git
repos for fresh / stale / behind cases (expected failures first).

### 4.3 Docs-only exception

CI-only change, covered by V1–V7; no behaviour of the product changes.

## 5. Refactoring assessment

| Trigger | Hit? | Decision |
|---------|------|----------|
| `.gitlab-ci.yml` > 900 lines | No (824) | Debt: split into `include:` files when the next feature adds > 50 lines; trigger recorded in TASK-0196 |
| sync logic duplicated in YAML | Prevented by design | Single `scripts/ci/track-sync.sh` |

## 6. Rollout and rollback

1. Pre-flight (owner, GitLab settings): `develop`/`main` protected,
   "Pipelines must succeed" enabled — otherwise a green pipeline is advisory
   and the gate is cosmetic.
2. Merge TASK-0196; check that develop pipeline is unchanged (no new jobs).
3. Pilot: create `track/pilot-ci`, push a commit, open a slice MR, verify
   V2/V3, then delete the branch.
4. Rollback: revert the TASK-0196 commit; track jobs disappear, MRs fall back
   to today's flow. Branches themselves need no migration.

## 7. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0196 | `.gitlab-ci.yml` rules/stage/jobs, `scripts/ci/track-sync.sh`, self-test, V1–V3/V6/V7 evidence | — |
| TASK-0197 | `docs/10-git-conventions.md`, docs/INDEX, PROJECT_STATUS, spike time-box regulation, V4/V5 evidence | TASK-0196 |

## 8. Open questions

None. SPEC-0032 open question 1 (idle track behaviour) is closed by D7.

## 9. Approval log

| Date | Event | Who | Phrase |
|------|-------|-----|--------|
| 2026-11-11 | Review packet prepared | agent | — |
| 2026-11-11 | APPROVED | Dmitry | "Хорошо, утверждаю!" |
