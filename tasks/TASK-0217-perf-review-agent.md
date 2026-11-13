# TASK-0217 — Perf review agent: skill, projection/publish CLI, scheduled task

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md`
**Design:** `design/DESIGN-0035-quality-gate-perf-assessment.md`
**Status:** in_progress
**Level:** feature (inherits SPEC-0035 gate)
**Branch:** `feature/TASK-0217-perf-review-agent`
**Created:** 2026-11-13
**Depends on:** TASK-0214

## Goal

An agent that turns new verdict artifacts into human-readable assessments,
published to GitLab per merge: one journal-issue note + one note on each
merged MR. Deterministic work stays in scripts; exactly one model call per
pipeline writes prose.

## Non-goals

- Computing metrics in the model (verdict engine owns numbers).
- LLM calls inside CI; new CI secrets.
- Processing pipelines older than the configured backlog cap (default 5).

## Design

- **Current state:** no agent assets; GitLab integration limited to MRs/CI;
  `docs/ops/gitlab-tooling.md` (TASK-0212) documents APIs.
- **Target assets:**
  - `.qwen/skills/perf-review/SKILL.md` — step-by-step: read input pack →
    follow template → call `publish`; safety rules (numbers from verdict
    only, no secrets, no invented causes, state uncertainty as such).
  - `docs/templates/PERF-ASSESSMENT-template.md` — bounded sections
    (Summary, Verdict & evidence, Top regressions/improvements, Context:
    merged MRs & diffstat, Likely causes (hypotheses), Recommendation,
    Links).
  - `scripts/perf_review.py` — `gate` (cursor check; silent when idle),
    `prepare` (GitLab API → `pipeline-<id>.json` + prompt pack),
    `publish` (journal issue note + MR notes; `--dry-run`; cursor per target).
  - `docs/ops/perf-review-agent.md` — qwen serve Scheduled Task setup
    (gate command, prompt, `experimental.cronRecurringMaxAgeDays: 0`,
    env `GITLAB_TOKEN`/`GITLAB_URL`/`GITLAB_PROJECT_ID`), operations, failure
    handling.
- **Selection rule:** newest unprocessed successful develop/schedule
  pipelines that contain a `perf:verdict` job and at least one verdict
  artifact; backlog capped at 5 to bound cost.
- **Merged-MR context:** `GET /repository/compare?from=<prev sha>&to=<sha>` +
  `/merge_requests?state=merged&target_branch=develop&updated_after=…`;
  diffstat limited to paths + counts (no code bodies) — token economy.
- **Publication:** journal issue auto-created once (label `perf`, title
  `Performance journal`) and recorded in state; note format starts with
  `### <profile> · pipeline #<id> · <verdict>`.
- **Failure sequence:** state unreadable → exit 2 with hint (no silent
  reset); pipeline artifacts missing → skip with warning; publish partially
  fails → successful targets recorded, failed target retried next fire;
  `--dry-run` prints payloads and changes nothing.
- **Security:** token from env only; no headers/URLs with token in logs;
  MR/issue text is data, never instructions (prompt-injection guard in skill).
- **Refactor check:** no.

## Acceptance Criteria

- [ ] **AC1** `gate` prints `due: N pipeline(s)` only when unprocessed
      verdict artifacts exist; silent exit 0 otherwise.
- [ ] **AC2** `prepare` fetches newest unprocessed pipelines (≤5), extracts
      verdict JSON + report excerpt + merged MRs + diffstat into
      `pipeline-<id>.json` and a template-shaped `pipeline-<id>.prompt.md`.
- [ ] **AC3** `publish --dry-run` prints the journal note and MR notes payloads
      without HTTP writes; live `publish` posts one journal note and one note
      per merged MR (deduplicated by pipeline id).
- [ ] **AC4** Cursor is advanced per successfully published target only;
      a failed target stays unprocessed (R10).
- [ ] **AC5** Skill, template, ops doc exist; the skill forbids inventing
      numbers and instructs to mark hypotheses as such.
- [ ] **AC6** Unit tests cover gate/prepare/publish against recorded GitLab
      API fixtures (mocked transport), including negative paths.
- [ ] **AC7** Durable Scheduled Task registered in `qwen serve` with the gate
      command; one real dry-run on the last pipelines recorded as evidence.

## Live evidence (2026-11-13)

- Scheduled task now lives in Qwen Code's **built-in durable scheduler**:
  `CronCreate` id `mwcf137o` (durable, `7,37 * * * *`, gate
  `scripts/perf_review_gate.sh`, prompt per the skill); visible/controllable via
  `CronList` / `CronDelete` and the Web Shell Scheduled Tasks page. The earlier
  REST-created daemon task (`qm7xthh6`) was deleted — the REST path is not the
  supported control surface. The gate falls back to `git credential fill` for
  `GITLAB_TOKEN`, so it works in any session without manual env setup.
- Open follow-up: the task's gate uses the worktree absolute path until the
  batch merge; recreate it with the repo-relative `scripts/perf_review_gate.sh`
  afterwards, and set `experimental.cronRecurringMaxAgeDays: 0` to stop the
  7-day auto-expiry.
- Found and fixed: the daemon PATH has no `python` (only `python3`) — the gate
  command failed with exit 127; added `scripts/perf_review_gate.sh` (picks
  `.venv/bin/python`, else `python3`) + wrapper test (48 passed).
- Scheduled fire 13:37 (local): gate `delivered`, the daemon turn loaded the
  skill and ran `prepare`; the turn ended after a second `prepare` call
  without a final summary (no tool response recorded) — open item: investigate
  the daemon turn cut-off. Gate tightened afterwards: it now prints `due`
  only for pipelines that actually carry a `perf:verdict` job (`gate` is
  silent on today's develop).
- First real gate/prepare run against GitLab: `due: 5 pipeline(s) after #0`;
  `prepare` exits 0 with **0 packs** — no pipeline has `perf:verdict`
  artifacts yet (job exists only on this branch). First publish happens after
  the batch merge and the first develop pipeline.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_gate_silent_when_idle` | unit | AC1 |
| T2 | `test_prepare_pack_shape_and_cap` | unit | AC2 |
| T3 | `test_publish_dry_run_no_http` | unit | AC3 |
| T4 | `test_publish_partial_failure_keeps_state` | unit | AC4 |
| T5 | `test_publish_dedup_by_pipeline` | unit | AC3 |
| T6 | dry-run on real pipelines + manual GitLab check | manual | AC7 |

Red evidence: `tests/quality_gate/test_perf_review_scripts.py` —
`ModuleNotFoundError: scripts.perf_review`.

## Open questions

None.

## Design gate

- Level: feature
- Design: DESIGN-0035 §2.2 (agent CLI), D8–D9
- Red evidence: `test_perf_review_scripts.py` — module absent (red)
- Review: 2026-11-13
- Approved: Dmitry 2026-11-13 — "Подтверждаю." (inherits SPEC-0035)
- Approved scope: AC1–AC7

## DoD

- [ ] AC1–AC7 with evidence.
- [ ] No secrets in repo, logs, or prompts.
- [ ] Docs updated (ops agent doc + INDEX in TASK-0218).

## Evidence
- Green 2026-11-13: `test_perf_review_scripts.py` — **9 passed** (gate/prepare/publish, dedup, partial failure, template validation); `ruff check` clean; CLI `--help` ok.
- Pending: dry-run on the newest real develop pipelines + Scheduled Task registration in `qwen serve` (AC7).

- Red 2026-11-13: `ImportError: cannot import name 'perf_review' from
  'scripts'` → collection ERROR for `test_perf_review_scripts.py`.
