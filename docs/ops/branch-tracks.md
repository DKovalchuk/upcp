# Track and Spike Branches

Process for `track/<epic>` and `spike/<topic>` branches. Source of truth:
`specs/SPEC-0032-branch-graph.md`, `design/DESIGN-0032-branch-graph.md`.
Mainstream flow (`feature → develop → main`, batch merges) stays unchanged —
see `docs/10-git-conventions.md`.

## Linear flow plus two branch types

```text
develop ← slice-MR ← track/<epic-slug>   (weeks; synced from develop)
spike/<topic-slug>                       (throwaway, outside promotion)
```

## track/&lt;epic-slug&gt;

Create from the current `develop`. The track task records goal, scope,
owner (one owner per track) and the expected slice list.

Cadence and return path:

- merge `develop → track` every 1–2 days and **always before a slice MR**;
  use a merge, never a rebase (traceability, same rule as batch merges);
- return work as small vertical slice MRs `track → develop`; a slice is a
  piece of the epic, not the whole epic;
- 2–5 related slice MRs go through the batch path
  (`docs/ops/merge-batches.md`) like any other member.

CI and gates:

| Trigger | Jobs | Behaviour |
|---------|------|-----------|
| push `track/*` | `backend:lint`, `backend:typecheck`, `backend:test`, `backend:migrations`, frontend jobs when `frontend/**` changed, `sync:check:track` | track cannot stay silently red; sync is advisory |
| slice MR `track/* → develop` | same jobs + `sync:check` (blocking) + `promote:slice` (manual) | promote is `blocked` until the owner plays it |

`sync:check` fails when the oldest unsynchronised `develop` commit is older
than 48 h. The message names the remedy (`merge origin/develop into
<branch>`). `promote:slice` is a gate only: it re-runs the check and never
merges by itself; the owner merges in the UI.

Idle and abandonment:

- a track idle > 1 week requires a full sync and green lint/test on HEAD
  before any slice MR;
- no automatic re-abandon: the owner decides to continue or close the
  track;
- review active tracks every 1–2 weeks; close or re-plan stale ones.

Owner duties: play `promote:slice`, merge the slice MR, keep the track
synced, review the track.

## spike/&lt;topic-slug&gt;

- a time-boxed research branch; the time-box is a **mandatory field of the
  spike task** (no default, decision 2026-11-11);
- outside the promotion graph: push runs lint+typecheck only — no
  promote/sync jobs, no full merge into `develop`;
- the primary output is knowledge: a report in the task and, when it
  matters, the knowledge base; the branch is deleted when the spike ends;
- valuable code returns as clean slice MRs through the normal flow, never
  as a big-bang merge of the spike branch.

## Observability

Job names are the monitoring point: `sync:check`, `sync:check:track`,
`promote:slice`. `sync:check`/`sync:check:track` publish `track-sync.txt`
(30 days) with the age and behind counters for post-mortems. Gate jobs also
print `sha=<HEAD> expected=<CI_COMMIT_SHA>` so the verdict is tied to the
exact commit.

## Server-side boundary (DESIGN-0202 H1)

The promote job is a **process signal**, not a boundary. The enforceable
boundary is the project settings. Verified 2026-11-12:
`only_allow_merge_if_pipeline_succeeds` was `false` and no branch was
protected — MR !146 merged while its pipeline was still running.

GitLab CE has no approval rules and does not enforce CODEOWNERS approvals
(API returns 404), so **owner-only merge** is the compensating control.
`.gitlab/CODEOWNERS` records intent; it becomes a control only on Premium.

Owner checklist (Maintainer+ token, once per project):

```bash
glab api --method POST projects/10/protected_branches \
  -f name=develop -f push_access_level=40 -f merge_access_level=40
glab api --method POST projects/10/protected_branches \
  -f name=main -f push_access_level=40 -f merge_access_level=40
glab api --method PUT projects/10 \
  -f only_allow_merge_if_pipeline_succeeds=true \
  -f only_allow_merge_if_all_discussions_are_resolved=true
```

Evidence snapshot (applied 2026-11-12 with `glab api` using
`GITLAB_HOST=gitlab.local:8929`, which authenticates as the owner
`dmitry.kovalchuk`; the default session is a Developer bot):

| Setting | Value | Checked |
|---|---|---|
| `only_allow_merge_if_pipeline_succeeds` | `true` | ✓ 2026-11-12 |
| `only_allow_merge_if_all_discussions_are_resolved` | `true` | ✓ 2026-11-12 |
| protected `develop` (push/merge = Maintainers, `allow_force_push: false`) | `push=[40] merge=[40]` | ✓ 2026-11-12 |
| protected `main` (push/merge = Maintainers, `allow_force_push: false`) | `push=[40] merge=[40]` | ✓ 2026-11-12 |

Negative proof (AC1), 2026-11-12: with MR !147's pipeline `running`, a
merge as the owner returned `{"message":"405 Method Not Allowed"}` — the
merge boundary is enforced by GitLab itself, not by the CI job.

CI-side hardening that does not depend on the token:

- `track-sync.sh` ignores `TRACK_SYNC_NOW` / `TRACK_SYNC_MAX_AGE_HOURS` when
  `CI` is set; the self-test opts in with `TRACK_SYNC_SELFTEST=1`;
- `--assert-sha` fails on `HEAD != CI_COMMIT_SHA`; all three gate jobs run it
  before measuring freshness;
- gate images are pinned to
  `python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b`
  and install git with `--no-install-recommends`. Refresh with
  `docker buildx imagetools inspect python:3.12-slim`, then update every
  occurrence in `.gitlab-ci.yml`.
