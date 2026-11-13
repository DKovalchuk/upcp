# TASK-0218 — Docs and baselines sync (closes TASK-0163)

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md` (AC7)
**Design:** `design/DESIGN-0035-quality-gate-perf-assessment.md`
**Status:** done
**Level:** standard (docs-only)
**Branch:** `docs/TASK-0218-perf-docs-baselines`
**Created:** 2026-11-13
**Depends on:** TASK-0213 … TASK-0217

## Goal

One coherent documentation set for performance assessment: the baseline/budget
document (closes TASK-0163), the updated quality-gate/ops docs, dashboard
inventory, INDEX and PROJECT_STATUS — all pointing at real files and numbers.

## Non-goals

- Promising budgets before data exists (initial table carries measured values
  from the last accepted runs, marked with dates and sources).
- Marking TASK-0163 done without its own AC1–AC4 verified against the new doc.

## Design

- **Current state:** TASK-0163 pending; `docs/ops/ci-quality-gates.md`
  describes the gate without the verdict stage; `docs/ops/grafana-dashboards.md`
  lists only runtime dashboards; INDEX has no perf/agent entries.
- **Target:**
  - `docs/testing/performance-baselines.md`: SLI/SLO/budget table
    (mixed-scenario throughput/latency/SLO, `dashboard/stats`, Lighthouse
    score, e2e load budget), each with value + date + source artifact;
    „How to reproduce“ (verdict profile, load, Lighthouse, analyzer);
    regression criteria (thresholds + noise guard + advisory policy).
  - `docs/ops/ci-quality-gates.md`: add `perf:verdict` (tier, artifacts,
    advisory), history carry-forward, nightly load path.
  - `docs/ops/grafana-dashboards.md`: „Perf Trends“ (dev-only), data source,
    metric family.
  - `docs/ops/observability-stack.md`: dev pushgateway service/port.
  - `docs/INDEX.md`: links for the three new docs (`gitlab-tooling.md`,
    `performance-baselines.md`, `perf-review-agent.md`).
  - `PROJECT_STATUS.md` + `CHANGELOG.md` (`[Unreleased]` entries).
  - `tasks/TASK-0163-performance-baselines.md`: closed with evidence links,
    stating AC1–AC4 are satisfied by the new document.
- **Verification plan (docs-only):** V1 every number in the table has a
  source artifact that exists; V2 all relative links resolve
  (`docs/INDEX.md` → files); V3 commands in „How to reproduce“ run in dry
  form (`--help` / fixture run); V4 TASK-0163 AC1–AC4 checked line by line.
- **Refactor check:** none.
- **Risks:** numbers go stale after calibration — document states “re-measure
  after major changes; verdict thresholds are advisory”.

## Acceptance Criteria

- [ ] **AC1** `docs/testing/performance-baselines.md` exists and satisfies
      TASK-0163 AC1–AC3 (table with sources/dates, reproduction section,
      INDEX link).
- [ ] **AC2** TASK-0163 AC4 respected: reproduction commands verified or
      explicitly marked as not run with the reason.
- [ ] **AC3** `ci-quality-gates.md`, `grafana-dashboards.md`,
      `observability-stack.md`, `INDEX.md` updated; all links valid.
- [ ] **AC4** `PROJECT_STATUS.md` and `CHANGELOG.md` updated; TASK-0163 closed
      with evidence pointers.
- [ ] **AC5** No secret, token, or CI variable value appears in the docs.

## Tests

| # | Check | Type | AC |
|---|-------|------|----|
| V1 | artifact paths in the table exist (`test -f`) | manual | AC1 |
| V2 | link check for new INDEX entries | manual | AC3 |
| V3 | reproduction commands dry-run / recorded reason | manual | AC2 |
| V4 | TASK-0163 AC walk-through | manual | AC1 |
| V5 | `git grep -nE "(glpat-|Bearer |password=)" docs/` — empty | manual | AC5 |

Red evidence: n/a (docs-only) — V1–V5.

## Open questions

None.

## Design gate

- Level: standard (docs-only)
- Design: this section
- Red evidence: n/a — V1–V5
- Review: 2026-11-13
- Approved: Dmitry 2026-11-13 — "Подтверждаю." (inherits SPEC-0035)
- Approved scope: AC1–AC5

## DoD

- [ ] AC1–AC5 with evidence.
- [ ] TASK-0163 status updated to done with links.
- [ ] No secrets introduced.

## Evidence
- Green 2026-11-13: `performance-baselines.md` written (V1 artifacts ok, V2 links 4/4, V5 clean); `ci-quality-gates.md` §8, `grafana-dashboards.md` Perf Trends, `observability-stack.md` §3.3a, CHANGELOG updated; TASK-0163 closed.

- (fill on completion)
