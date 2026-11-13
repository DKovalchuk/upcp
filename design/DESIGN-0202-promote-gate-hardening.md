# DESIGN-0202 — Hardening promote/sync-гейта (B′)

**Task:** `tasks/TASK-0202-promote-gate-hardening.md`
**Spec:** SPEC-0032 §8 (security-аспект)
**Base design:** DESIGN-0032 (D1–D8), delta-документ
**Status:** approved
**Created:** 2026-11-12
**Level:** feature

> Delta to DESIGN-0032. Decisions D1–D8 of the base design stay valid;
> this document only adds the security contour. IDs `H1..H7` are stable.

## 1. Current state (verified 2026-11-12)

| Area | Fact | Evidence |
|---|---|---|
| CI jobs | `sync:check` (MR, `track/*`), `sync:check:track` (push `track/*`), `promote:slice` (MR `track/*`, manual, non-interruptible) | `.gitlab-ci.yml` |
| Gate script | `TRACK_SYNC_NOW` / `TRACK_SYNC_MAX_AGE_HOURS` read from env; self-test uses them | `scripts/ci/track-sync.sh:14-15` |
| Contract tests | 9 checks incl. `--self-test`, no checks for env override / SHA / digests / server settings | `backend/tests/test_ci_track_config.py` |
| **Server boundary** | `only_allow_merge_if_pipeline_succeeds=false`, `only_allow_merge_if_all_discussions_are_resolved=false`, protected branches — **none**, approval rules API — 404 (CE) | `glab api projects/10` |
| Observed consequence | MR !146 merged while its pipeline was still running | GitLab UI 2026-11-12 |

**Conclusion:** the promote job is a process signal, not a boundary. Today
nothing at the server level prevents merging `develop` with a red or
unfinished pipeline, and the MR pipeline executes `.gitlab-ci.yml` from the
source branch, which the MR itself can edit.

## 2. Target — option B′

`B′` = B with CE-compatible compensating controls (approval rules and
CODEOWNERS approvals are Premium; API returns 404).

**H1. Server boundary (owner action).**
- protect `develop` and `main`: push/merge = Maintainer only, no force push;
- `only_allow_merge_if_pipeline_succeeds = true`;
- `only_allow_merge_if_all_discussions_are_resolved = true`;
- evidence: API responses recorded in `docs/ops/branch-tracks.md`.

**H2. Env override removed from the CI path.**
`track-sync.sh` ignores `TRACK_SYNC_NOW` / `TRACK_SYNC_MAX_AGE_HOURS` when
`CI` is set, unless `TRACK_SYNC_SELFTEST=1` (only the self-test sets it).
CI jobs never set the variable.

**H3. SHA binding.**
`sync:check` and `promote:slice` assert `git rev-parse HEAD` equals
`$CI_COMMIT_SHA`; mismatch → exit 1 with both values printed. This makes the
job's verdict explicitly about the commit GitLab is gating.

**H4. Pinned runtime.**
`python:3.12-slim` → `python:3.12-slim@sha256:<digest>` in every gate job;
`apt-get install --no-install-recommends git`. Digest update procedure is
documented next to the variable; apt package version stays floating and is
recorded as accepted risk (Debian stable, official image).

**H5. CODEOWNERS as declared intent.**
`.gitlab/CODEOWNERS` lists `.gitlab-ci.yml`, `scripts/ci/`, `specs/`,
`design/`. In CE it does **not** enforce approvals — it documents ownership
and becomes effective on a Premium upgrade. Not counted as a control.

**H6. Gate scope unchanged.**
`promote:slice`/`sync:check` stay branch-name-based. Deterministic
"is this MR really part of a track" detection by merge-base/diff was
rejected: false positives on mainstream MRs and it still cannot stop a
source-branch CI rewrite — the server boundary is the real fix.

**H7. Batch delivery.**
TASK-0202 lands through `batch/dev-infra-hardening` (SPEC-0031): one heavy
`quality:gate` + `deploy:dev` per batch.

## 3. Decisions

| ID | Decision | Why |
|----|----------|-----|
| D1 | Adopt B′ (server boundary + compensating controls), not A or C | A/C add branch heuristics that still cannot stop a source-branch CI rewrite; the enforceable boundary is project settings |
| D2 | Do not promise CODEOWNERS/approval enforcement | CE lacks it (404); documenting a control that does not exist would be worse than none |
| D3 | Env overrides allowed only with `TRACK_SYNC_SELFTEST=1` | Keeps the self-test reproducible while removing the MR-controllable lever |
| D4 | SHA assertion in both gate jobs | Cheap, makes the verdict auditable against the exact commit |
| D5 | Pin images by multi-arch digest; apt version floating (accepted risk) | Digest removes the "silently new image" class; apt pinning in slim images breaks on every Debian point release |
| D6 | Server settings evidenced by API snapshot in docs | Repo must show the boundary is on, not just claim it |
| D7 | Owner-only merge stays the authority | Same as DESIGN-0032 D3; no token on the runner |

## 4. AC ↔ test matrix

| AC | Verification | Type | Red first |
|----|--------------|------|-----------|
| AC1 | Project settings API: `only_allow_merge_if_pipeline_succeeds=true`, protected `develop`/`main`; negative merge attempt on a failed pipeline returns 405 | API check | n/a (server state) |
| AC2 | `test_ci_track_config.py`: run `track-sync.sh` with `CI=true TRACK_SYNC_NOW=<future>` on a stale repo → still exit 1 | unit (shell) | yes |
| AC3 | `test_ci_track_config.py`: `--assert-sha` helper with `CI_COMMIT_SHA` mismatch → exit 1, message carries both SHAs | unit (shell) | yes |
| AC4 | `.gitlab/CODEOWNERS` exists and lists the four paths; API snapshot block in `docs/ops/branch-tracks.md` | contract + docs | yes (file absent) |
| AC5 | Every gate job image matches `python:3.12-slim@sha256:[0-9a-f]{64}`; `apt-get install` uses `--no-install-recommends`; `git diff --stat` only CI/CODEOWNERS/docs | contract | yes |

## 5. Implementation map

| File | Change |
|---|---|
| `scripts/ci/track-sync.sh` | env guard (H2), `--assert-sha` mode (H3) |
| `.gitlab-ci.yml` | digest pins (H4), SHA assert step in `sync:check` / `sync:check:track` / `promote:slice` |
| `.gitlab/CODEOWNERS` | new, H5 |
| `backend/tests/test_ci_track_config.py` | +4 checks (AC2–AC5) |
| `docs/ops/branch-tracks.md` | server-settings checklist + API evidence block |
| `PROJECT_STATUS.md`, `CHANGELOG.md` | status/record |

## 6. Observability

- Job logs print `sha=<HEAD> expected=<CI_COMMIT_SHA>` on every gate run.
- `track-sync.txt` keeps `age/behind`; SHA line added.
- Server settings evidence is dated in docs; a mismatch is visible in the
  API snapshot diff.

## 7. Risks and rollback

| Risk | Mitigation |
|---|---|
| Owner cannot apply settings (permissions) | AC1 blocked, task stops; no CI change is pretended to be a boundary |
| Digest pin blocks a needed base-image security update | documented one-line refresh + re-run gate; digest recorded in design |
| "Pipelines must succeed" blocks a merge while `promote:slice` is unplayed | intended for track MRs; mainstream MRs have no promote job |
| Batch grows > 5 MRs or > 48 h | split the batch; TASK-0202 can ship alone if it is the only approved member |

Rollback: revert the CI commit and the CODEOWNERS file; restore project
settings from the API snapshot (values recorded before the change).

## 8. Refactoring assessment

No refactor. `.gitlab-ci.yml` stays below the 900-line trigger; the gate
logic remains in one script.

## 9. Batch plan

`batch/dev-infra-hardening` members in merge order:
1. TASK-0202 (this delta, CI hardening)
2. TASK-0205 (role catalog polish)
3. TASK-0192 (bootstrap sync)
4. TASK-0204 (Delivery a11y)

Each member is approved and green before entering; the batch MR lists
members, order, risks and rollback per `docs/templates/BATCH-template.md`.

## 10. Open questions

None.

## 11. Approval log

| Date | Event | Who | Phrase |
|---|---|---|---|
| 2026-11-12 | Option B′ chosen | Dmitry | "B′ — серверная граница (Рекомендую)" |
| 2026-11-12 | Design approved | Dmitry | "Утверждаю." |
