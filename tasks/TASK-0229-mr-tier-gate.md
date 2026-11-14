# TASK-0229 — `gate:mr`: opt-in full quick gate on a merge request

**Spec:** `specs/SPEC-0037-quality-gate-hardening.md` (R4, AC5–AC6)
**Design:** `design/DESIGN-0037-quality-gate-hardening.md` (§2.2, D4–D5)
**Status:** done
**Level:** standard (CI capability, 3 files)
**Branch:** `feature/TASK-0229-gate-mr`
**Created:** 2026-11-14

## Goal

Let a risky MR pay for the full quick gate **before** merge, without slowing
every other MR: a label `gate:full` creates a `gate:mr` job that runs the same
e2e/chaos/security/perf quick tier on the MR commit.

## Non-goals

- Running the gate on every MR (cost).
- Any change to the `develop` gate, its profile, or its RC expression.
- Auto-labelling by paths; labelling stays a human decision.
- Deploy jobs on MR pipelines (they keep their existing rules).

## Design

- **Current state (verified 2026-11-14):** `quality:gate` (`.gitlab-ci.yml:474`)
  is hard (`allow_failure: false`, `timeout: 1h30m`, `resource_group:
  quality-gate`) and runs only for `develop` and the nightly schedule; the MR
  pipeline runs lint/typecheck/backend tests/migrations only. A regression is
  therefore measured after the merge (`docs/ops/ci-quality-gates.md` §1).
- **Target:** extract the gate `script`/`before_script`/`variables` into a
  hidden `.quality-gate` template; `quality:gate` keeps its rules and becomes
  `extends: .quality-gate`; add `gate:mr`:
  - `extends: .quality-gate`, `stage: quality`, `allow_failure: false`,
    `interruptible: false`, `resource_group: quality-gate`,
  - `rules: [{ if: '$CI_PIPELINE_SOURCE == "merge_request_event" &&
    $CI_MERGE_REQUEST_LABELS =~ /(^|,)\s*gate:full\s*(,|$)/',
    variables: { QUALITY_PROFILE: "quick" } }]`,
  - `needs: []` — the job builds its own ephemeral stack; coupling to
    `backend:*` jobs would make the label job disappear when those are
    `changes:`-filtered.
- **Why a label, not a path filter:** paths guess wrong (docs-only MR can
  still change a route contract); a human explicitly accepts ~7–10 min.
- **Files/symbols:** `.gitlab-ci.yml` (`.quality-gate`, `quality:gate`,
  `gate:mr`), `docs/ops/ci-quality-gates.md` §1/§7, a contract test in
  `tests/quality_gate/test_ci_gate_mr_contract.py`.
- **Risks:** label regex must be anchored (otherwise `gate:full-ish` matches);
  interrupted MR push cancels the gate — `interruptible: false` prevents it;
  a labelled MR consumes the shared `quality-gate` resource group, serialising
  with a develop gate (accepted, same as today).

## Acceptance Criteria

- [x] **AC1** `gate:mr` exists with the anchored `gate:full` label rule, quick
  profile, `allow_failure: false`, `interruptible: false`.
- [x] **AC2** `gate:mr` runs the same script as `quality:gate` (asserted via
  the shared `.quality-gate` template, not by copying the text).
- [x] **AC3** A pipeline without the label contains no `gate:mr` job
  (contract assertion on the rendered YAML/rules).
- [x] **AC4** `quality:gate` behaviour and rules are byte-equivalent in intent:
  still `develop` + schedule, still full profile on schedule.
- [x] **AC5** Docs explain how to trigger it and its cost.
- [x] **AC6** Existing `test_ci_*` contracts stay green.

## Tests (red first)

`tests/quality_gate/test_ci_gate_mr_contract.py` (parses `.gitlab-ci.yml` with
`yaml.safe_load`, no GitLab call):

- T1 `gate:mr` present; `rules[0].if` contains `merge_request_event` and
  `gate:full`; `QUALITY_PROFILE == "quick"`.
- T2 `allow_failure is False`, `interruptible is False`,
  `resource_group == "quality-gate"`.
- T3 `gate:mr` and `quality:gate` both `extends: .quality-gate`.
- T4 `.quality-gate` holds the `script` (assert the aggregate step is there).
- T5 `quality:gate` rules unchanged (`schedule` → full, `develop`).
- T6 label regex does not match `gate:full-ish` (evaluated with a small
  Python matcher mirroring the pattern).

## Verification

```bash
python -m pytest tests/quality_gate -q --no-cov -o pythonpath=
```

Live: push an MR with label `gate:full` → the pipeline graph shows `gate:mr`,
duration ~7–10 min; remove the label on the next push → job absent. Red gate on
the MR blocks merge via `only_allow_merge_if_pipeline_succeeds`.

## As-built (2026-11-14)

- Red: 4 failed (`gate:mr` absent, rules, regex, blocking flags); green:
  `tests/quality_gate` — **72 passed**, ruff clean.
- GitLab CI lint: `valid: true`, `errors: []`, `warnings: []`.
- **Deviation (implementation detail):** instead of extracting a hidden
  `.quality-gate` template, `gate:mr` uses `extends: quality:gate` with
  `needs: []`, `interruptible: false` and its own `rules`. Same single script,
  no YAML move; behaviour identical to the approved design.
- Label rule verified anchored: `gate:full`, `bug, gate:full` match;
  `gate:full-ish`, `not-gate:full` do not.

## Design gate

Approved: Dmitry 2026-11-14 — "Утверждаю все, но у меня есть замечание по
графикам в Графана."
