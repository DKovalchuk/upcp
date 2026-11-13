# TASK-0212 — GitLab tooling inventory (all processes)

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md` (AC8)
**Design:** `design/DESIGN-0035-quality-gate-perf-assessment.md`
**Status:** done (approval inherited from SPEC-0035 gate)
**Level:** standard (docs-only)
**Branch:** `docs/TASK-0212-gitlab-tooling`
**Created:** 2026-11-13

## Goal

Inventory of what our self-hosted GitLab CE 19.2.4 actually offers, what is
absent, and how each capability maps onto our processes — so agents stop
re-deriving limits and stop inventing parallel mechanisms.

## Non-goals

- Configuring new GitLab features (boards, milestones, releases, webhooks).
- Changing the MR/batch/quality-gate process itself.

## Design

- **Current state:** no tooling inventory existed; capabilities were probed
  ad hoc per task (security pushgateway, pipeline schedules, artifacts).
- **Target:** `docs/ops/gitlab-tooling.md` — instance facts, available
  capabilities with current/recommended usage, absent capabilities, usage map
  by process (planning, spec flow, MR review, batches, quality gates, perf
  assessment, releases, docs, automation), standardized automation patterns,
  cautions, probe evidence.
- **Files:** add `docs/ops/gitlab-tooling.md`; link from `docs/INDEX.md`
  (Ops table) and reference from `docs/ops/ci-quality-gates.md` where the
  verdict artifacts flow is described (TASK-0218).
- **Verification plan (docs-only):** V1 probe table reproduced with read-only
  API GETs; V2 every “available” row has an endpoint probe (HTTP 200) and
  every “absent” row a 404/CE note; V3 `docs/INDEX.md` links resolve;
  V4 no secrets or CI variable values in the document.
- **Refactor check:** none.
- **Risks:** capability drift after a GitLab upgrade — the doc states the
  probe date and instance version; re-probe on upgrade.

## Acceptance Criteria

- [ ] **AC1** `docs/ops/gitlab-tooling.md` exists with §1 instance facts,
      §2 available (probed), §3 absent, §4 process usage map, §5 automation
      patterns, §6 cautions, §7 evidence.
- [ ] **AC2** Every process row names its home document (`PROJECT_STATUS.md`,
      `docs/04-spec-flow.md`, `docs/ops/merge-batches.md`,
      `docs/testing/performance-baselines.md`, …).
- [ ] **AC3** Automation patterns state the security rules (token via env,
      never CI variable values, confidential-note risk, merge verification).
- [ ] **AC4** `docs/INDEX.md` links the doc; no dead relative links.
- [ ] **AC5** No secret, token, or CI variable value appears in the document.

## Tests

| # | Check | Type | AC |
|---|-------|------|----|
| V1 | API probe table re-run matches §7 (200/404 as recorded) | manual | AC1, AC2 |
| V2 | `grep -n "docs/" docs/ops/gitlab-tooling.md` — every path exists | manual | AC4 |
| V3 | `git grep -nE "(glpat-|Bearer )" docs/ops/gitlab-tooling.md` — empty | manual | AC5 |

Red evidence: n/a (docs-only) — verification plan V1–V3.

## Open questions

None.

## Design gate

- Level: standard (docs-only, verification plan instead of red tests)
- Design: this section + DESIGN-0035 (AC8)
- Red evidence: n/a — V1–V3
- Review: 2026-11-13 (design packet with SPEC-0035)
- Approved: Dmitry 2026-11-13 — "Подтверждаю." (inherits SPEC-0035)
- Approved scope: AC1–AC5

## DoD

- [ ] AC1–AC5 satisfied with evidence.
- [ ] Tests/verification recorded.
- [ ] Docs and `PROJECT_STATUS.md` updated.
- [ ] No secrets introduced.

## Evidence
- Green 2026-11-13: document + INDEX links; V1 artifacts ok, V2 links ok (4/4 files), V5 secrets scan: only pre-existing placeholder examples in old docs, none in new files.

- Document written 2026-11-13: `docs/ops/gitlab-tooling.md`.
- Probe evidence recorded in §7 (200/404 per endpoint, GraphQL work items,
  jobs/artifacts API, notes API).
- INDEX links added (Ops + Testing tables).
- V1–V3 verification runs at completion (see AC).
