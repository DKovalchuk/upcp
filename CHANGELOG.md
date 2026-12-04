# Changelog

All notable changes to UPCP will be documented in this file.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
Versioning: [SemVer 2.0](https://semver.org/) — 0.x.y for pre-1.0 development, 1.0.0 when production-ready.

## [Unreleased]

### Build — schema-affecting dependencies pinned (TASK-0308)
- `fastapi==0.165.1`, `starlette==1.10.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.4` in `backend/requirements.txt`: `docs/contracts/openapi.json` is generated from the live app, so unpinned versions made the committed schema depend on when and where `pip install` ran (the same job passed in the morning and failed after lunch)
- Verified identical output in the local venv (3.14) and a fresh `python:3.12-slim`: `contracts: OK (4 file(s))`
- Full suites on the upgraded stack: backend 1760 passed, `tests/race`+`tests/quality_gate` 180 passed
- Upgrades of these four are now a deliberate MR that regenerates the contracts

### Race contour — T5 double submit fills the last empty smoke slot (TASK-0272)
- New probe `delivery-t5-component-double-submit` (class T5, O4): eight clients post the same component payload **without a slug** behind a barrier, then the payload is retried once — exactly one 201 and the rest 409, one component
- UPCP has no `Idempotency-Key`, so T5's observable contract is the unique key the server derives itself (slug from name); SPEC-0036 §16 records that boundary
- Smoke now covers T1, T4 and T5 — the class set `PROFILE_CLASSES` has had since day one
- Calibrated in both directions on the stand: honest `clean 0/5 (9 attempts)`, mutant with `conflict_on_unique` removed → `probabilistic bug 6/10 (1×500)`, so the probe is sensitive
- Taxonomy: 10 probes (T1 ×4, T4 ×4, T5 ×1, T6 ×1); `tests/race`+`tests/quality_gate` 180 passed

### Identity — a duplicate agent name is 409, not 500 (TASK-0281, SPEC-0040 R6)
- Found by the new `identity-t4-agent-name` probe: eight workers creating an agent with the same name produced **7×500 instead of 409** (`bug 4/5`), because `create_agent` flushed without mapping the unique violation
- Fixed with `conflict_on_unique` around the flush (the TASK-0227/0290 pattern); no pre-check added — the unique index is the authority, a pre-check would be a TOCTOU of its own
- Regression test: `backend/tests/test_agent_create_commit.py::test_a_duplicate_agent_name_is_a_conflict_not_a_server_error` (red: IntegrityError, green: Conflict); backend 1760 passed
- Probe after the fix: `clean 0/5 — exactly one winner among 8`; class T4 puts it in the merge-time smoke set
- Taxonomy: 9 probes now (T1 ×4, T4 ×4, T6 ×1)

### Race contour — identity area: agent → token probes (SPEC-0040, TASK-0280)
- New area `identity`, two T1 probes reusing O1: `identity-t1-agent-then-token` (agent created, token issued immediately — the gate-3296 class) and `identity-t1-token-then-use` (fresh key must authenticate `GET /agent/me` — the TASK-0143 class); N chains behind a barrier, O1 judges the representative pair
- Both are class T1, so the merge-time smoke set runs them; names are `race-id-*` and the raw key never leaves the header
- Calibration was attempted and recorded honestly: an honest build is `clean 0/5`, but a mutant without `db.commit()` also stays `clean 0/5` — at 8 and even 50 workers. The window between the response and the teardown commit does not open in a single-process uvicorn, so these probes guard the endpoints, not the class; the class's primary guard remains the static audit (TASK-0211)
- `docs/ops/race-taxonomy.md` now lists 8 probes (T1 ×4) and says where behavioural sensitivity is absent
- New slot 280–289 for SPEC-0040; `tests/race`+`tests/quality_gate` 179 passed

### Docs — the contour's own work is formalised as specs and designs (SPEC-0038/0039)
- `specs/SPEC-0038-finding-delivery.md` + `design/DESIGN-0038-finding-delivery.md`: problem, goals, methods, contracts, R1–R7, AC1–AC7 with named tests, D1–D8, risks and rollback for the issue + Telegram delivery (TASK-0295)
- `specs/SPEC-0039-contour-trust.md` + `design/DESIGN-0039-contour-trust.md`: noise floor, attempt timeout, failure isolation, run budget, oracle O6 and the weekly mutation canary — R1–R10, AC1–AC10, D1–D12 (TASK-0296…0299)
- Both are retrospective: they record what was built, including the TDD deviation for TASK-0295 (tests after the module) instead of presenting it as red-first
- Tasks 0295–0299 point at their spec and design; the in-task `## Design` stays as the as-built note; the lane registry claims the new spec/design paths

### Race contour — taxonomy in the repo (TASK-0271)
- `docs/ops/race-taxonomy.md`: classes T1–T15 and oracles O1–O13 with provocations, contracts, implemented probes, the coverage matrix and the recipe for adding a probe; the draft it came from was never committed, so probes kept re-inventing classes
- O6's redefinition is recorded (persistence read-back, TASK-0298) and the draft's "no 5xx/timeout" invariant is folded into the shared rules; SPEC-0036 §15 points at the document
- Two contract tests keep it honest: every hypothesis names a registered oracle and an existing scenario; the document describes the implemented oracles and classes
- Runbook and `docs/INDEX.md` link the taxonomy; `tests/race`+`tests/quality_gate` 178 passed
- Weekly canary schedule created (id 2, `17 4 * * 1` Europe/Moscow, `RACE_CANARY=1`) with the Maintainer token

### Race contour — weekly mutation canary (TASK-0299)
- `tests/race/canary.py`: `mutate` plants the "2xx without a persisted row" defect by anchor (a refactored handler fails loudly with "update the mutant"); `verify` judges a run as `--expect clean` (honest build) or `--expect bug` (mutant, strict — probabilistic does not count)
- `race:hunt` gained the canary steps, guarded by `RACE_CANARY=1`, ordered after the honest run's log capture: honest check → mutate + restart → mutant check; a blind contour fails the job and sends a Telegram "canary did not fire" (best-effort)
- Weekly schedule is an owner action (cron + `RACE_CANARY=1`); without the variable the command prints `canary: skipped`
- Live proof on the stand: `canary[clean]: honest build: probe is green`, `canary[bug]: mutant: probe is red (bug)`; `tests/race`+`tests/quality_gate` 176 passed

### Race contour — O6: a 2xx must be readable on the next request (TASK-0298)
- New oracle `O6`: after a successful write the probe reads the object back by id; a 404/5xx readback means "success was not persisted", a non-2xx write means "nothing was created", and untagged observations are `env` (a probe bug, not a verdict)
- `Observation` gains `check` (`write`/`readback`) so the oracle never guesses which call proved what
- New hypothesis `delivery-t1-project-persisted` (T1, 8 workers, unique slugs): create a project, read it back immediately — class T1 puts it in the merge-time smoke set as well
- Live calibration on the stand: `clean 0/5` on an honest build, `bug 5/5` on a mutant that answers 2xx and deletes the row — the phantom-success class (TASK-0293) is now caught black-box, without looking into Postgres
- Runbook §4 documents all four oracles; `tests/race`+`tests/quality_gate` 163 passed

### Race contour — one hung scenario no longer eats the night (TASK-0297)
- Every probe attempt runs under `asyncio.wait_for` (`RACE_ATTEMPT_TIMEOUT`, 90 s); a timeout is an `env` verdict, never a finding
- A scenario exception is isolated the same way (`scenario crashed: …`): the remaining hypotheses still run, and a cancelled job is still cancelled (no swallowing)
- `RACE_RUN_BUDGET` (45 min) is checked before each hypothesis; past it no new probe starts, `findings.json` gets `outcome: budget_exhausted` plus `skipped_hypotheses`, and the run exits 0 without findings
- A partial run is reported honestly: Telegram says what was not checked, files no issue; a finding confirmed before the budget still gets its issue, with a "partial run" note
- Tests: 7 isolation tests (red first: 6 failed) — `tests/race`+`tests/quality_gate` 157 passed

### Race contour — noise floor: a single violation is a lead, not a finding (TASK-0296)
- `classify` now judges only conclusive attempts: `bug` = every conclusive attempt failed (≥2), `probabilistic bug` = ≥2 violations on ≥20 % of the sample, anything less (including 1/5) = `flake`; a run with no conclusive answer stays `env`
- The first violation grows the sample in the same run: +5 repeats up to 10, at most two blocks; a clean or deterministically broken probe keeps its declared repeats
- `flake` no longer creates a GitLab issue or a Telegram message, but stays in `findings.json`, the run log and the gate report
- `reproducibility` counts real violations against attempts, and `detail` no longer reports a transport error while a real violation exists
- Gates and the nightly now go red only on a reproduced violation; 16 classifier tests (red first: 10 failed) — `tests/race`+`tests/quality_gate` 150 passed

### Race contour — a finding becomes a GitLab issue plus a human Telegram note (TASK-0295)
- `tests/race/gitlab.py`: one open issue per fingerprint (`race-finding` + `<!-- race-fingerprint:… -->` marker); the body carries expected vs observed, the exact repro command, the evidence table, the app-log tail, the suspected layer, a fix checklist and the build (branch/commit/pipeline); `repro.sh`, `findings.json` and the log are uploaded and linked. A repeat run adds a note instead of a second issue
- `tests/race/explain.py`: plain-language wording per class/oracle — what happened, why it matters, how to fix — so the owner does not need the run in head
- `tests/race/notify.py`: the Telegram message is HTML (`parse_mode=HTML`), names the issue number, and stays silent on `clean`/`flake`; an `env` run speaks but files no issue
- `tests/race/runner.py`: `findings.json` now records `provocation`/`expected`/`probe` and the run `context` (branch, commit, pipeline, job); new `--notify-run <dir>` replays a finished run
- CI: notification runs as its own step **after** the app-log capture in `quality:gate` and `race:hunt`, so the issue ships the traceback of the failing run; delivery stays best-effort (`|| true`, exit code untouched)
- Tests: 13 notify + 4 issue contract tests, updated gate/hunt CI contracts — `tests/race`+`tests/quality_gate` 134 passed

### Race contour — T6 claim probe, Telegram alerts, two defects found and fixed (TASK-0220/0270/0292…0294)
- T6 claim probe (`tests/race/scenarios/delivery_t6.py`): N distinct agents with N keys minted through `POST /agents` → `POST /agents/{id}/tokens` (scope `agent:workflow`, header `X-Agent-Token`), a control claim that separates `env` from a finding, one ready task, `asyncio.Barrier`; hypothesis enabled in the nightly profile
- O5 tightened to `losers=(409,)` (D3): a 403 in the claim race is a broken authorization, not a conflict
- Telegram notifications for the contour (`tests/race/notify.py`): a confirmed finding or an `env` run is a message; `clean`/`flake` stay silent; credentials reuse the perf bot (env → 0600 file); delivery is best-effort and never changes a verdict or exit code
- The contour's unit tests (`tests/race/test_*.py`) now run in the gate's first step — a red oracle fails a merge instead of waiting for a live hunt
- **TASK-0293 (found by T6)**: `NotificationTrigger` wrote `user_id='system'`, which the `notification.user_id → user_account` FK rejects; the swallowed flush error left the request transaction aborted, so `claim` answered 2xx while persisting nothing (0 claims, 8/8 "winners"). Fixed: undeliverable recipients are skipped, delivery failures stay inside a SAVEPOINT, and the caller's transaction is untouched
- **TASK-0294 (found by T6)**: `WorkflowService.claim` lost the `uq_task_claim_active` race as an unhandled `UniqueViolation` → 500; now `conflict_on_unique` maps it to 409 (same class as TASK-0227 for slugs)
- TASK-0292: `docs/contracts/db-schema.md` renders unique constraints (`Unique: \`uq_feature_project_slug\` (project_id, slug), \`slug\``), so a unique key missing from a model can no longer hide behind a "complete" dashboard
- TASK-0270 closed with an amended AC2: the #661 root cause did not reproduce (0/1200) and no gate failed after TASK-0303; the 500 class is now observable (request_id + app logs + Telegram escalation) and the residual risk is documented
- Evidence: T6 8/8 phantom wins → 4/5 × 500 → `clean 0/5` after both fixes; nightly 5/5 clean, smoke 4/4 clean; backend 1758 passed; red-first on all four new contracts

### Quality gate — performance assessment stage (SPEC-0035 / TASK-0212…0218)
- `perf:verdict` (stage `quality`, advisory): deterministic per-merge verdict `improved|neutral|regressed|insufficient_data` from Locust repeats (median), a rolling reference (median of ≤5 prior runs, baseline fallback) and a noise guard `max(threshold, 2×MAD)`; nightly load runs through the same path with `profile=load`
- History carry-forward via `perf-history.json` job artifact (no bot commits); `perf-verdict.{json,md}` retained 90 days
- `verdict` profile (20 users × 45 s × 3 repeats); `runner.py` honors `repeats` and aggregates medians
- Dev contour gains a `pushgateway` (`UPCP_PORT_PUSHGATEWAY`, 39098) + `upcp-pushgateway` scrape job; the CI job joins `upcp-dev_default` through the Docker Engine API and pushes `upcp_perf_*` gauges (best-effort)
- Grafana «Perf Trends» dashboard (`upcp-perf-trends`) in a dev-only provider (7 zero-safe panels)
- Perf-review agent: `.qwen/skills/perf-review`, `docs/templates/PERF-ASSESSMENT-template.md`, `scripts/perf_review.py` (`gate|prepare|publish`, template-validated, cursor-managed) publishing to a GitLab journal issue + merged-MR notes
- Perf-review alerts (TASK-0226): every assessment is also written to `.qwen/state/perf-review/pipeline-<id>.report.md`; `publish` raises a deterministic alert on `verdict=regressed` or a regression not seen in the previous run — a `perf-alert` GitLab issue plus a Telegram `sendDocument` with the report file (credentials from env or a 0600 file outside the repo; best-effort, never blocks publication); free-form assessment with humour, heading contract kept; schedule is twice a day (`17 9,18 * * *`)
- Verdict artifact (TASK-0225): `deltas` keeps every regressed/improved entry plus at most 20 unchanged (sorted by `|change_pct|`), new `summary` counters and `scenarios[]` with the full run as the push-body source; the markdown ends with a footer naming hidden counts, so the table stays readable without dropping data
- Event-only perf reports (TASK-0305, supersedes TASK-0226 delivery): the gate is silent unless T1 (sharp drop beyond θ with a sample gate) or T3 (the same SLO breached on two consecutive runs) fires; one live-language report per event, delivered to Telegram only (no journal/MR notes, no issues); 5-run/24-h cooldown per fingerprint, numbers validated against the event pack, quiet runs cost zero model calls
- Docs: `docs/testing/performance-baselines.md` (closes TASK-0163), `docs/ops/gitlab-tooling.md`, `docs/ops/perf-review-agent.md`, updated quality-gate/Grafana/observability docs
- MR tier (TASK-0229): `gate:mr` extends `quality:gate` and runs the quick gate on an MR labelled `gate:full` — blocking, non-interruptible, own ephemeral stack; default MR pipelines are unchanged
- Tests: 16 verdict-engine, 5 CI-contract, 7 metrics/dashboard, 9 agent-script, 15 alerting tests — red first (11 failed + 2 collection errors), green after implementation

### Frontend — Delivery accessibility (TASK-0204)
- Task rows and board cards open from the keyboard: a real `<button>` with `aria-label` plus an explicit Enter/Space handler; mouse handlers and e2e selectors are preserved
- Row and select-all checkboxes expose `role="checkbox"` + `aria-checked` (tri-state `mixed`); the task skeleton is `role="status"`/`aria-busy`, the bulk toolbar is `aria-live="polite"`, search is `type="search"` with an accessible name
- Mobile pointer targets ≥ 44×44 (`min-h-[44px] … sm:min-h-7`, `min-h-11 … sm:min-h-8`); the header wraps and the loading board collapses to one column below `sm`
- Red 8 failed → green 9 a11y tests; full frontend 502 passed (was 493); `npm run build` (tsc -b) RC=0

### Process — Bootstrap scaffold sync (TASK-0192)
- `bootstrap_upcp.py` ships the four spec/design/task/batch templates and `docs/ops/merge-batches.md` as live copies read from the repo on every run — no second text that can drift
- Embedded process docs gain §4.1 Design Gate (micro/standard/feature, P1–P17 planning gate) and §4.2 Batch merges in the generated `AGENTS.md`, `## Design gate` + P1–P17 in `docs/04`, `## Batch merges` in `docs/10`, and an approval preflight in `prompts/01`
- Drift gate: `test_bootstrap_scaffold.py` generates a scaffold into a temp dir and asserts byte-identical templates plus the markers — red 4 failed at `d7a721f`, green 7 passed

### Agents — Role catalog polish (TASK-0205)
- One shared secret scanner (`tests/_secret_scan.py`, JWT included) and one shared `tests/_paths.py` replace two ad-hoc copies and repeated `parents[2]`
- `git check-ignore` runs once per suite with `--stdin -z` instead of one spawn per role file
- The fan-out contract (separator, `чисто`, verdict markers) is checked inside the header block only; `aspect-reviewer` now defines the sentinel inside its format block
- `app_info` reads `app.version` — the fourth version copy in `main.py` is gone, guarded by a label-level test
- Canonical commands pinned in `qa-engineer`; `lsp` stays privileged (recorded decision)
- Red 7 failed → green 45 contract tests; full backend 1691 passed; catalog now has 21 checks (was 16)

### Process — Promote gate hardening (DESIGN-0202, TASK-0202)
- `track-sync.sh` ignores `TRACK_SYNC_NOW`/`TRACK_SYNC_MAX_AGE_HOURS` when `CI` is set (an MR can edit its own pipeline variables); the self-test opts in with `TRACK_SYNC_SELFTEST=1`
- `--assert-sha` prints `sha=<HEAD> expected=<CI_COMMIT_SHA>` and fails the gate on mismatch; all three gate jobs run it
- Gate images pinned to `python:3.12-slim@sha256:5e2bdb…` (all eight occurrences) and git installed with `--no-install-recommends`
- `.gitlab/CODEOWNERS` records gate ownership; GitLab CE does not enforce CODEOWNERS approvals, so owner-only merge stays the compensating control
- Server boundary applied 2026-11-12 with the owner credential: protected `develop`/`main` (push/merge = Maintainers, no force push), `only_allow_merge_if_pipeline_succeeds=true`, `only_allow_merge_if_all_discussions_are_resolved=true` — API snapshot in `docs/ops/branch-tracks.md`

### Data — Orphan notifications (TASK-0206)
- All 39 dev notifications were undeliverable (`default` 21, `system` 17, one deleted account) — the whole table had no valid target; deleted in one transaction with a `/tmp` backup, then `VALIDATE CONSTRAINT fk_notification_user_id_user_account`
- `scripts/check_schema_integrity.py` on dev: `OK (0 warning(s))`, exit 0; row counts of the other ten tables unchanged; stage was already valid
- Side effect documented: `system`/`default` inserts are now rejected by the FK exactly as on stage — notification bucket contract tracked by TASK-0164 (O4)

### Process — Legacy status audit (TASK-0207)
- Six M11–M15 tasks reconciled with the code instead of their `Status` field: TASK-0094/0095/0098 closed as as-built, TASK-0088/0093/0099 narrowed to the real remainder
- Residuals filed: TASK-0208 (M15 REST context-pack decision + graceful shutdown drain), TASK-0209 (a11y hit zones, audit scroll hint, lazy dialogs, bundle budget)
- Evidence: 86 targeted backend tests, frontend `npm run build` RC=0 and 493 tests; `docs/AUDIT_FOR_AGENTS.md` marked as a historical snapshot

### Knowledge base — Layer 1 (SPEC-0034, TASK-0200)
- Generated contracts: `docs/contracts/{openapi.json, api-endpoints.md, db-schema.md, migrations.md}` from `app.main` (102 paths, 38 tables, head 0024) with a hard `docs:contracts` CI gate
- `docs/kb/library-notes.md` pins 8 stack versions with official sources; `kb_sync_docs.py --check` fails on a dependency bump without a refreshed note
- `docs/kb/README.md` — retrieval map, conflict hierarchy, layer-2 triggers; no pgvector migration before one is met
- `api-design.md` links the generated inventory and fixes the OpenAPI paths (root, not `/api/v1`); `data-model.md` marked as the target narrative
- Gate defects found and fixed: `GIT_DEPTH=1` hid history from `git log`, and `CI_COMMIT_SHA` outranked `git log` for `last_verified`

### Knowledge base — Eval gate (SPEC-0034, TASK-0201)
- `scripts/kb_search.py` — deterministic BM25-lite retrieval over the four sources (no network, no database), contract `search_kb(query, top_k, sources)`
- 25 golden queries across docs, contracts, library notes and task experience; gates recall@5 >= 0.80 and MRR >= 0.60
- Baseline measured on the committed corpus: **recall@5 0.980, MRR 0.827**; red runs were fixed in the scorer (plural stem, identifier split, filename stem), never by lowering thresholds
- `kb:eval` CI job with a JUnit report runs the eval in the MR pipeline

### Data — Schema integrity (TASK-0203)
- 0024 collapses the 26 duplicate FK pairs created by 0019 (it dropped the wrong constraint name) into one canonical `fk_…` with the intended ON DELETE
- Adds `notification.user_id → user_account` (CASCADE, `NOT VALID` while 39 dev orphans remain) and `agent_inbox_event.task_id → task` (SET NULL) + index; `user_id` narrowed to `varchar(36)`
- Downgrades repaired: 0008 drops indexes with `if_exists`, 0019 no longer recreates duplicates, 0023 only narrows `file_path`, 0021 drops only existing columns
- `backend:migrations` now checks integrity after upgrade and after both downgrade chains (`0023→0021`, `0019→0018`)

### Agents — Role catalog (SPEC-0033, TASK-0198)
- Nine project roles in `.qwen/agents/`: planner, backend-developer, frontend-developer, database-architect, qa-engineer, aspect-reviewer, cybersecurity-engineer, doc-researcher, documenter
- Read-only roles locked by allowlist and `approvalMode: plan`; developers get no `agent`/`cron_*`/`send_message`; `model` stays inherited (routing by the leader)
- Each role ends with a checkable output contract (`scope`, `files`, `evidence`, `risks`, …); `aspect-reviewer` keeps its fan-out row contract
- `.qwen/agents/` is versioned (`.qwen/*` + `!.qwen/agents/`); `.qwen/settings.json` stays ignored — no local token in git
- Contract test `backend/tests/test_agent_role_catalog.py`: 16 checks (secret scan, git tracking, per-role fields), red on a clean HEAD → green
- TASK-0199 pilots: 9 roles on real tasks, read-only write attempt blocked by allowlist, fan-out 8 agents / 7 aspects / 0 failures; follow-ups TASK-0202–TASK-0205

### Process — Track and spike branches (SPEC-0032, TASK-0196/0197)
- `track/<epic>` gets its own CI pipeline (`backend:lint`, `backend:typecheck`, `backend:test`, `backend:migrations`, frontend on `frontend/**` changes) and an advisory `sync:check:track`
- New `promote` stage: `promote:slice` is manual, non-interruptible and blocking; it is a gate only and never merges by itself
- `sync:check` blocks a slice MR when the oldest unsynchronised `develop` commit is older than 48 h; sync jobs use `GIT_DEPTH: 0` (full history) while the global depth stays 1
- `spike/<topic>` pushes run lint+typecheck only; time-box is a mandatory task field (no default), output is knowledge, branch is deleted
- Sync/promote jobs register `$CI_PROJECT_DIR` in git `safe.directory` (the job container UID differs from the checkout owner); the live pilot blocked a 75 h-stale track with `sync: required age=75h behind=23`
- Process detail in `docs/ops/branch-tracks.md`; `docs/10-git-conventions.md` keeps the pointer; mainstream flow unchanged

### Process — Batch merges (SPEC-0031, TASK-0193/0194)
- Merge to `develop` in logical batches of 2–5 approved MRs from one spec/feature area (≤ 48h) via `batch/<area>-<slug>` and one batch MR — one heavy develop pipeline and one `deploy:dev` per batch
- Member MRs retarget to the batch, merge in dependency order; batch is frozen before the integrated MR-tier pipeline; heavy `quality:gate` stays develop-only (no CI changes)
- Failure handling: bisect by member, single revert of the batch merge commit or fix-forward; journal in `docs/ops/merge-batches.md`
- Exclusions: hotfixes, security incidents, rollbacks, unrelated changes; single MRs go directly
- `BATCH-template.md` for batch MR descriptions; TASK-0195 retrospective after 2 batches / 2 weeks

### Process — Design Gate (SPEC-0030, TASK-0190/0191)
- Mandatory Design Gate for standard/feature work: design → review → explicit Dmitry approval → production code; red tests may be written before approval
- Three levels (micro/standard/feature); feature designs live in `design/DESIGN-XXXX-*.md`, standard tasks use `## Design`, micro uses `## Micro-design`
- P1–P17 define planning complete with evidence; review packet, recorded approval phrase, reopening on material changes, emergency hotfix path
- Refactoring triggers with three decisions: refactor now, separate task first, or accepted debt with trigger and deadline
- Templates for SPEC/DESIGN/TASK; `AGENTS.md` §4.1; `docs/04-spec-flow.md`; `prompts/01` preflight stops without approval
- Bootstrap scaffold sync filed as TASK-0192 (visible debt)

### Fixed — project overview & delivery board (TASK-0186, TASK-0187)
- Project overview widgets (health, task distribution, velocity, recent activity) query by project UUID instead of slug — `/api/v1/projects/upcp/health` returned 404 while the UUID endpoint worked
- Delivery opens on the kanban board by default; the list view is a toggle
- Board, task detail panel and forms use the canonical snake_case lifecycle statuses (`in_progress`, `ready_for_review`); hyphenated values (`in-progress`, `review`) were rejected by the API with 422 and `in_progress` cards fell into the Backlog column
- `POST /api/v1/tasks/{task_id}/move` resolves the shortest lifecycle path (e.g. `backlog → ready → claimed → in_progress`), persists one final status and publishes one `task.status_changed` event with the path; human returns to Backlog / cancellation / reopen live in `HUMAN_TRANSITIONS`, while `PATCH /tasks/{id}` keeps the strict agent graph (422)
- Board and overview widgets load **all** project tasks (`fetchAllProjectTasks`, pages of 100, hard cap 1000) — the API default page of 20 hid 34 of 54 tasks on the dev project; task distribution uses canonical status keys
- Task card redesign: two-line title, priority label, feature chip, status badge, assignee, quick "Move to" menu; task detail sheet rework: wide sticky header, canonical status picker, metadata row, icon tabs and unified empty states

### CI — quality gate reliability (TASK-0189)
- Gate tears down `upcp-test-ci-*` (`down -v --remove-orphans`) before build/up: a cancelled gate skips `after_script` and the next run reused an unhealthy redis before any suite started (pipelines 575/577)
- Playwright timeout raised to 60s and e2e helpers click the Delivery list toggle with auto-wait instead of probing `isVisible()`, removing cold-start/timeout flakes (gates 573/575/579)
- Contract test pins the teardown-before-up ordering

### Observability — deployed dev contour (TASK-0188)
- `deploy:dev` now starts the `observability` profile for `upcp-dev`: Prometheus 39096, Grafana 33003, Loki 3103, Tempo 3203, OTLP 4323/4324, Alertmanager 39097 — the deployed dev stack was exposing `/metrics` to nobody
- `docker-compose.stage.yml`: Prometheus config path is `UPCP_PROMETHEUS_CONFIG`-driven (`prometheus-stage.yml` default) and the collector label is env-driven (`stage` default, `dev` in deploy:dev), so one compose file serves both stage and dev
- Contract tests for the contour wiring + docs (`docs/11`, `docs/ops/observability-stack.md` §8.3)

### Security — AuthN/AuthZ rework (SPEC-0028, TASK-0168–0173)
- FastAPI-native authentication: `web_auth`/`agent_auth` router dependencies replace the path-string `AuthMiddleware` (deleted) and `PUBLIC_PATHS`; default-deny via the surface registry + AC1 route-enumeration contract (every route answers 401 without credentials)
- Split surfaces: web API (JWT) vs agent API (agent key, incl. `/mcp`); MCP `tools/call` principal binding — `agent_id`/`answered_by`/`created_by_id` must equal the authenticated principal (`-32001`), spoofing matrix + class guard for future tools
- Agent keys: mandatory TTL on issuance (`UPCP_AGENT_TOKEN_TTL_DAYS`, default 90), fail-closed scopes (new keys without scopes get `[]`), per-route scope gates (`agent:self|workflow|mcp` → 403 + metric/log/span)
- RBAC Phase B: 36 new `require_permission` gates (43 total), new `require_role`/`require_superuser`, 19 seed permission pairs, EN/RU gate table
- Rate limiting: two layers — IP floor over every path (zero prefix hardcodes, default-deny) + per-surface policy (`UPCP_RATE_LIMIT_WEB/AGENT_MAX/WINDOW`), fail-open on Redis outage, threadpool execution

### Architecture — identity layering (SPEC-0029, TASK-0174–0177)
- `identity/repositories.py` + `cache_provider.py` + `SubjectStateService`/`AgentTokenService`/`verify_detailed` — presentation does zero direct DB/Redis in the request-auth hot path (contract-tested); permission cache behind the provider
- Cross-context cleanup: `agent_endpoints`/`agent_self` consume delivery/quality public services (`AgentActivityService`, …); DDD context-boundary contract gate (exact-set baseline, mutation-tested)
- Surface-aware observability: `X-Request-ID` prefixed `web:`/`agent:` (sanitized), `surface` field in JSON logs, span attrs `upcp.auth.surface`, additive metrics label `surface`
- Aspect-review (independent) → 8 findings fixed in-branch (`fail-closed scopes`, rate fail-open+threadpool, MCP identity args, JWT memo, AC gaps); medium/low → TASK-0178

### Observability — stage contour (TASK-0180)
- `docker-compose.stage.yml`: prometheus/grafana/loki/tempo/otel-collector under the `observability` profile — stage ports 39093/33002/3102/3202/4321/4322 (disjoint from dev/test), loopback-only binds, dedicated `*-stage-data` volumes; CI deploy jobs never activate the profile
- Stage scrape config `observability/prometheus-stage.yml` (`environment: stage` label, no pushgateway job); app `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317`; `opentelemetry-exporter-otlp-proto-grpc` added to requirements (OTLP export activates on the next image build — until then the existing console fallback)
- `.env.stage.example` observability ports section + runbook (`docs/11` §Observability, `docs/ops/observability-stack.md` §8.1); 5 contract tests in `test_observability_configs.py`

### Observability — dev contour (TASK-0181)
- `docker-compose.yml`: prometheus/grafana/loki/tempo/otel-collector under the `observability` profile — dev ports 39090/33000/3100/3200/4317-4318 (disjoint from test/stage), loopback-only binds, dedicated `*-dev-data` volumes; plain `up -d` never starts them
- `observability/prometheus-dev.yml` (`environment: dev` label, no pushgateway job); app `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317`
- `tracing.py`: OTLP exporter selected when `OTEL_EXPORTER_OTLP_ENDPOINT` is set even for `UPCP_ENV=local` (dev opt-in), `http://` scheme → insecure gRPC target, console fallback preserved; verified live — `service.name=upcp-backend` spans reach Tempo
- `otel-collector-config.yaml`: environment label is env-driven (`${env:OTEL_DEPLOYMENT_ENVIRONMENT:-test}`) — dev/stage collectors no longer mislabel metrics as `test`
- `.env.example` +4 contour ports; docs/11 + `docs/ops/observability-stack.md` §8.2; 5 compose-contract tests + 8 tracing selection tests

### Fixed — UI login race (TASK-0185)
- After a successful `POST /auth/login` the SPA stayed on `/login`: `navigate('/')` ran while `/auth/me` was still in flight, so `AuthGuard` saw `isAuthenticated === false` and bounced back. `setTokens` now reports loading until the user is fetched, and `/login` redirects an already authenticated session to the dashboard
- Regression test `setTokens keeps the guard in loading until the user is fetched` (red → green); `tsc`/`oxlint` clean

### DevOps — dev re-seed + seed tooling sync (TASK-0184)
- dev environment re-seeded on the durable data path: 3 projects / 11 features / 54 tasks / 25 audit events; `verify_seed.py` 56/56 PASS
- `seed_mechanisms.py`: agent keys carry `scopes` (SPEC-0028 fail-closed made unscoped keys deny-all → 403 instead of the expected 409/404), and the forbidden-edge probe uses a dedicated `ready_for_review` task instead of a task moved by earlier steps
- `seed_dev.py`: third project (DePIN AI Network) so the portfolio view and `project_count ≥ 3` check hold
- `seed_backfill.sql`: psql `seed_email` variable instead of the hardcoded `admin@dev.com`; `verify_seed.py` mints an `agent:mcp` key for the MCP check (web JWT no longer accepted)

### DevOps — durable data paths for deployed environments (TASK-0183)
- `deploy:dev`/`deploy:stage` pass absolute `UPCP_DATA_POSTGRES`/`UPCP_DATA_REDIS` under `/var/lib/upcp/data` — compose binds resolve on the host, so the old relative paths lived inside the runner's `/builds` clone and every deploy re-initialised the database (stage/dev wiped 2026-11-06, dev again 2026-11-07)
- Pre-flight guard in both deploy jobs fails before `up -d` if a data path is relative or under `/builds`; contract test `test_deploy_data_paths.py` pins it
- compose keeps `./data/*` defaults for local runs; docs/11 §Data paths documents the canonical root and the one-off migration recipe

### Observability — contour adequacy fixes (TASK-0182)
- **Metrics actually emitted**: auth attempts, claims, heartbeats, evidence uploads, rate-limit hits, Redis operation outcomes, DB-pool gauges (15s sampler) and task-status gauges (30s sampler) — eight declared metrics were never written, leaving eight panels permanently empty
- **Rate limiting is observable**: the limiter is mounted inside metrics/tracing, so 429 responses are counted (`upcp_http_requests_total{status="429"}`) and traced; blocked requests increment `upcp_rate_limit_hits_total{endpoint}`
- **OTLP logs**: `setup_logging` ships app logs to the collector → Loki when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (opt-out `OTEL_LOGS_EXPORTER=none`, attached to the `app` logger only); new logs panel in the overview dashboard
- **Alerts work**: `alerts.yml` uses the exported `upcp_*` names (three rules were dead), Prometheus forwards to a new Alertmanager service (dev :39094 / stage :39095) with an AppDown inhibit rule; `postgres-exporter`/`redis-exporter` back the DB/Redis rules
- **Dashboards**: error-rate panels read 0% instead of "No data" (`or vector` + non-zero denominator), Go-runtime panels replaced by Python GC / process uptime, shared dashboards moved to `dashboards/common` (security stays test-only), panels use `${prometheus_ds}`/`${loki_ds}` variables instead of generated datasource hashes
- `.env.example`/`.env.stage.example` + alertmanager port; docs/11 + `observability-stack.md` §7.2/§7.3/§8.2/§9; 8 new contract tests + 17 instrumentation tests

### Docs
- `docs/security/auth-rbac` (EN/RU) rewritten for dependency-based auth + agent key TTL/scopes; rate-limit docs describe the two-layer scheme; `.env.example` +4 rate vars + agent TTL

## [0.22.0] — 2026-10-17 — M20 — Extended Features

### S22.1: Real-Time Notifications via SSE (TASK-0115)
- Backend SSE endpoint `GET /api/v1/notifications/stream` (StreamingResponse, keepalive 15s)
- `sse_manager` broadcast wired to event bus in `shared/event_setup.py`
- Frontend `use-sse.ts`: fetch-based stream reader with Authorization header, reconnect 3s→30s backoff, invalidates notifications/dashboard queries
- Critical-event toasts; NotificationBell falls back to 30s polling
- `tests/test_sse.py` (6 tests)

### S22.2: File Uploads for Evidence (TASK-0116)
- Evidence attachments with file upload (was URLs only)

### S22.3: Bulk Task Operations (TASK-0117)
- Bulk task status/assignee operations

### S22.4: Task Comments + Audit Export (TASK-0118)
- Task comments, audit export

### S22.5: Port Externalization (TASK-0119)
- All host-published compose ports under `${UPCP_PORT_*:-default}` (dev/test/stage)
- `.env.example` port block renamed to `UPCP_PORT_*`; scripts + e2e read ports from env

### Dashboard Redesign (SPEC-0025, TASK-0120–0128)
- KPI drill-down with status filters, task-distribution donut, velocity chart
- Clickable attention sections with "View all", PortfolioTable (status column, row click, Show more), project selector with URL `?project_id` scoping
- Attention endpoint accepts `project_id`; sticky project selector
- 37 dashboard unit tests; TASK-0128 e2e/a11y/security matrix remains

### Universal Filtering (SPEC-0026)
- Backend + shared FilterBar with URL-synced filters, StructurePage filters, AgentCenter status fix (spec still DRAFT)

### Sprint Polish
- Sprint 5: task editing + password change; Sprint 6: git-links in TaskDetailSheet; Sprint 7: Quality tab CRUD + dead code cleanup

### CI/CD
- **TASK-0136 retention**: registry expiration policy (keep_n=10 SHA-only, dev/stage/latest protected), per-build local cleanup, manual `maintenance:cleanup` job, docs `docs/ops/ci-retention.md`
- **Deploy tag mismatch fixed**: compose images via `UPCP_BACKEND_IMAGE`/`UPCP_FRONTEND_IMAGE`, per-branch `FLOAT_TAG` (`:dev` develop / `:stage` main), main no longer overwrites `:dev`
- `frontend/package-lock.json` re-synced with recharts tree (`npm ci` was failing in CI)

### Test Environment — Phase 1: Foundation (SPEC-0024)
- **docker-compose.test.yml**: Expanded with Redis, Locust (master+workers), OWASP ZAP, Kali Linux, test data seeder, full observability stack (Prometheus, Grafana, Loki, Tempo, OTel Collector)
- **Metrics**: New `shared/metrics.py` with 11 Prometheus metrics (HTTP, business, infra) + `metrics_middleware.py` for automatic HTTP instrumentation
- **/metrics endpoint**: Added to `main.py` for Prometheus scraping
- **Observability configs**: `prometheus-test.yml`, `loki-config.yaml`, `tempo-config.yaml`, `otel-collector-config.yaml`
- **Grafana**: Provisioning for datasources + dashboards, test/overview.json dashboard
- **Test data seeder**: `tests/infrastructure/seeder.py` with small/medium/large profiles, clean-slate + seed pattern
- **Locust**: `tests/performance/locustfiles/common.py` (UPCPBaseUser) + `scenario_mixed.py` (mixed workload across all API endpoints)
- **.env.test**: 14 ports for core, perf, security, and observability services
- **SPEC-0024**: Full specification in `specs/SPEC-0024-test-environment.md`

## [0.21.0] — 2026-08-12 — M19 — Test Quality & Architecture

### S21.1: Test Infrastructure (TASK-0112)
- Centralized conftest.py with all model imports for create_all()
- Added pytest markers: slow, integration, unit
- Added @vitest/coverage-v8 to frontend

### S21.2: Service-Layer Tests (TASK-0113)
- test_delivery_service.py: FeatureService, TaskService, SubtaskService unit tests
- test_quality_service.py: EvidenceService, ReviewRoundService, QualityGate unit tests
- test_reporting_service.py: ReportService, NotificationService unit tests
- test_lifecycle_integration.py: full project→feature→task→evidence→review→complete

### S21.3: Event Bus (TASK-0114)
- shared/events.py: EventBus with subscribe/publish/error handling
- shared/event_setup.py: wires events to NotificationTrigger
- Replaced 7 direct NotificationTrigger calls with event_bus.publish()
- Wired setup_event_handlers() to app lifespan
- test_event_bus.py: 7 EventBus tests

### Bug Fixes
- Fixed 403 on GET /agents/{id} — removed ownership check for read access
- Fixed Base UI error #31 — removed Tooltip wrapper around DropdownMenuTrigger
- Fixed pipeline warnings: JWT key length, vi.mock hoisting, lint warnings, bandit B310, pip-audit fallback

## [0.20.0] — 2026-08-12 — M16 + M18 — Notifications, Analytics & UX

### M16: Notifications & Reporting (S18.2-S18.4)

#### Notification Channels (S18.2 — TASK-0101)
- NotificationChannel model: email/webhook channels with config, active toggle
- NotificationDelivery model: delivery tracking with status/errors
- Migration 0020: notification_channel + notification_delivery tables + indexes
- EmailChannel: SMTP send with TLS, config validation
- WebhookChannel: HTTP POST with HMAC-SHA256 signature, 3x retry
- ChannelService: CRUD, dispatch to all active channels, test send
- REST API: list, create, delete, toggle, test endpoints

#### Analytics Service (S18.3 — TASK-0102)
- AnalyticsService: project_trends, agent_performance, team_velocity, health_history, agents_overview
- 5 REST API endpoints with query params (weeks, days, project_id, agent_id)

#### Analytics Frontend (S18.4 — TASK-0103)
- AnalyticsPage with TrendChart, VelocityChart, AgentPerformanceCard
- ChannelsSettingsTab: backend-backed channel CRUD (replaces localStorage)
- /analytics route added
- 8 new API functions, 5 new hooks

### M18: UX Polish, Accessibility & Settings (S20.1-S20.4)

#### Accessibility (S20.1 — TASK-0108)
- BoardView: KeyboardSensor for accessible drag-and-drop
- FeatureSection/ComponentCard: div→button with aria-expanded/controls
- BreadcrumbBar: ol/li structure with aria-current="page"
- SavedViewsDropdown: aria-labels on trigger/delete buttons

#### Settings Redesign (S20.2 — TASK-0109)
- 5-tab settings page: Profile, Notifications, Channels, Appearance, About
- ARIA: tablist, tab, tabpanel roles with aria-label/aria-selected
- Toggle switches: role=switch with aria-checked

#### Notification UX (S20.3 — TASK-0110)
- Full /notifications page with type filter (Select dropdown) and read/unread toggle
- Click-to-navigate on notifications, error handling with toast
- Mark individual/all read with error handling

#### Project Dashboard (S20.4 — TASK-0111)
- HealthScoreCard: SVG ring chart with score and trend indicator
- TaskDistributionChart: SVG donut chart with legend
- VelocitySparkline: SVG bar chart (8 weeks)
- RecentActivity: audit event feed

### CI/CD Pipeline
- Restructured: CI (lint+test) → CD (build+deploy:dev auto on develop, deploy:stage manual on main)

## [0.19.0] — 2026-08-12 — M17 — Security & Stability

### Security Hardening (S19.2 — TASK-0105)
- MCP endpoints now require JWT Bearer token or X-Agent-Token (was: unauthenticated)
- LLM providers no longer return fake summaries — NullProvider raises NotImplementedError (501 for callers)
- CSP header hardened: removed unsafe-eval, added wasm-unsafe-eval
- Agent detail endpoints enforce ownership — non-admin users can only manage agents they created
- Auth/rate-limit middleware use explicit UPCP_DISABLE_AUTH / UPCP_DISABLE_RATE_LIMIT flags (was: env="test" guard)

### Database Hardening (S19.3 — TASK-0106)
- Migration 0019: 17 indexes on FK/status columns + 26 ForeignKeys with explicit ondelete (CASCADE/SET NULL)
- N+1 fix: agent_claims endpoint uses batch IN query instead of per-claim get

### Architecture Cleanup (S19.4 — TASK-0107)
- Notification triggers: all 7 exception handlers now log warnings instead of silently swallowing
- Deleted dead auth/ module (legacy RBAC, replaced by identity/)
- Agent inbox now queries AgentInboxEvent table (was: empty stub returning [])
- Migrated @app.on_event('startup') to lifespan context manager (no more deprecation warnings)
- Notification target resolves from task assignee (fallback: "system" only when no user found)

### Critical Bug Fixes (S19.1 — TASK-0104)
- Fixed fetchProjectTasks URL query string construction
- Project Settings route now shows correct tab
- TopBar Profile/Settings items navigate to /settings
- SettingsPage version reads from VITE_APP_VERSION (was: hardcoded "0.14.0")
- Dashboard "New Project" navigates to /projects

## [0.17.0] — 2026-08-11 — M15 — Agent Workflow

### Backend (S17.1)
- Clarification REST endpoints: POST /tasks/{id}/clarifications, POST /clarifications/{id}/answer
- Stale claim reaper: asyncio background loop + POST /internal/reaper/tick endpoint (5min stale, 15min dead)
- Agent inbox events: AgentInboxEvent model + CRUD (create, list, mark_read, mark_all_read, count_unread)
- Lifecycle enforcement: validate_transition() on TaskService.update() prevents illegal state changes
- Agent metrics: tasks_completed, success_rate, is_stale, status on GET /agents/{id}
- Agent detail endpoints: /agents/{id}/claims, /activity, /evidence, /reviews, /clarifications
- Migration 0018: agent_inbox_events table

### Frontend (S17.2–S17.4)
- Agent Center page: grid/table view, search, filters, create dialog (/agents)
- Agent Detail page: profile header + 5 tabs (Claims, Activity, Evidence, Reviews, Clarifications) (/agents/:id)
- TaskDetailSheet restructured: dedicated Clarifications, Evidence, Reviews tabs (6 tabs total)
- ClarificationBanner: context field, answer display, answer input, state-aware
- BoardView: agent avatar + heartbeat progress bar on task cards
- EvidenceTab: attach form, accept/reject actions
- ReviewsTab: create review round button
- Evidence/Review hooks: useCreateEvidence, useAcceptEvidence, useRejectEvidence, useCreateReviewRound

### E2E Testing
- 23 Playwright tests against real Docker environment (port 3072)
- Tests: health, projects, delivery, board, task detail, agent center, agent detail, navigation, search, dark mode
- nginx config fixes: server_name localhost, /health route to frontend

### Fixed
- TypeScript build: EvidenceCreate optional fields, null/undefined in ReviewVerdictCard, unused imports
- nginx 502: server_name missing localhost, /health proxied to backend instead of frontend
- TaskDetailSheet tab overflow: reduced from 8 to 6 tabs

## [0.16.0] — 2026-08-07 — M14 — Performance & Accessibility

### Performance (S16.1)
- Bundle splitting: lazy routes via React.lazy for all pages
- staleTime for React Query hooks (reduce unnecessary refetches)
- BoardView: single /tasks endpoint (was N parallel queries)

### Accessibility (S16.1)
- aria-labels on all icon-only buttons
- Touch targets ≥ 44px on interactive elements
- Horizontal scroll hints on wide tables

## [0.15.0] — M13 — Architecture & Backend Cleanup

### Backend (S15.1–S15.3)
- Git Provider PATCH endpoint
- OpenAPI documentation on all 12 routers
- N+1 query fixes in Search, PortfolioService (75% query reduction)
- Pagination consistency across quality endpoints
- Response schemas: Pydantic response_model on 15+ endpoints
- `/projects/{id}/tasks` endpoint with filters (status, feature, assignee)
- Eager loading for task claims, heartbeats, clarifications

### Frontend (S15.1–S15.3)
- Settings page with theme toggle, API info, about section
- `useProjectId` hook deduplication (6 components refactored)
- api.ts split into 10 domain modules
- Business logic extracted to hooks (useTaskDetail, useSubmitReviewVerdict)
- UUID resolution via component/module lookup maps
- CommandPalette cleanup, dead code removal
- Delivery bug fixes: task counter, drag-and-drop invalidation, feature status

### CI/CD
- Fixed REGISTRY variable in deploy job
- Fixed nginx DinD volume mount (Dockerfile.nginx)
- Added GIT_STRATEGY:clone + GIT_CLEAN_FLAGS for clean workspace
- Dev environment on port 3072, test on port 3071
- ENVIRONMENTS.md with all credentials and quick commands

## [0.14.0] - 2026-07-30

### Security (S14.2 — M12 Security Hardening)
- CORS: configurable origins via `UPCP_CORS_ORIGINS` env var (comma-separated)
- CORS: configurable allowed headers via `UPCP_CORS_ALLOW_HEADERS` env var
- CORS: wildcard `*` origins rejected in production envs
- SSRF: GitHub adapter validates owner/repo format (alphanumeric, dots, hyphens, underscores)
- SSRF: `validate_url_not_internal()` blocks private/internal IPs (127.x, 10.x, 192.168.x, 169.254.x, ::1)
- SSRF: `GitProviderCreate.provider_type` restricted to `Literal["github", "gitlab", "bitbucket", "local", "other"]`
- Error sanitization: catch-all `Exception` handler returns generic message (no stack traces)
- Error sanitization: git adapter errors no longer expose raw stderr
- Dependency scanning: `pip-audit`, `npm audit`, `trivy` jobs now block pipeline on failures

### Fixed (S14.1 — M12 Critical Fixes)
- `/health` endpoint now checks PostgreSQL via `SELECT 1` (was Redis-only)
- HealthPage Database card shows real connection status (was hardcoded "Connected")
- HealthPage now shows Redis status card
- `HealthResponse` schema updated with nested `db` and `redis` fields
- TaskDetailSheet Execution tab shows real agent claims, heartbeats, clarifications, evidence, reviews (was 100% hardcoded mock data)
- Added GET endpoints: `/tasks/{id}/claims`, `/tasks/{id}/heartbeats`, `/tasks/{id}/clarifications`
- AgentActivitySummary fetches real agent activity from `/dashboard/agent-activity` (was static empty state)
- Added `GET /dashboard/agent-activity` endpoint (active agents with task + heartbeat data)
- ReportsPage: fixed `createReport` URL (`/reports` → `/reports/daily`) — generation was completely broken
- ReportsPage: export uses `apiRequest` wrapper (was raw `fetch`, no auth token)
- ReportsPage: fixed `revokeObjectURL` race condition (was called synchronously after `a.click()`)
- EntityFormDialog: replaced native `<select>` with shadcn `<Select>` component
- EntityFormDialog: fixed `useEffect` dependency causing form state loss on parent re-render
- EntityFormDialog: removed dead `subtaskFields` code
- ProjectList: imports field definitions from `entity-fields.ts` (was duplicated locally)

### Added (S14.1)
- `check_db_health()` function in `database.py`
- `DashboardService.active_agents()` method
- `useTaskClaims`, `useTaskHeartbeats`, `useTaskClarifications`, `useTaskEvidence`, `useTaskReviewRounds` hooks
- `useAgentActivity()` hook
- `AgentActivityItem` TypeScript type
- `HealthCheckResult` TypeScript type
- `exportReportMarkdown()` API function
- 19 new backend tests, 8+ new frontend tests

## [0.13.0] - 2026-07-27

### Added (M11)
- AttentionDashboardService: 9 sections (needs_review, open_questions, blocked_tasks, stale_claims, failed_dod, rejected_tasks, agent_verdicts_waiting, low_health_projects, recent_activity)
- Project health score calculation (weighted formula)
- PortfolioService: aggregate stats across all projects
- Notification model + migration 0016
- NotificationService: create, list, mark_read, mark_all_read, unread_count
- API: /dashboard/attention, /projects/{id}/health, /portfolio/overview, /notifications CRUD
- Attention Dashboard frontend: 7 sections with real data, auto-refresh 30s
- Notification Bell: unread count badge, dropdown with mark-as-read
- Saved Views: localStorage-backed filter persistence
- Keyboard Navigation: j/k, Enter, Esc, [/]

### Added (M10)
- Models: Evidence, ReviewRound, ReviewFinding with state machines
- DoDItem.required_evidence_type for evidence-gated quality
- Migration: 0015_create_evidence_review
- Services: EvidenceService, ReviewRoundService, ReviewGateService
- API: Evidence CRUD, review rounds, submit-for-review gate
- MCP: 4 new tools (list_evidence, attach_evidence, list_review_rounds, submit_review_verdict)

### Added (M9)
- Models: TaskClaim, Heartbeat, ClarificationRequest, TaskDependency
- Lifecycle: state machine with 10 states, valid transitions enforced
- Dependencies: DFS cycle detection, no-self-dep check constraint
- API: 4 workflow endpoints + 3 agent self-service endpoints
- MCP: 8 new workflow tools
- Migrations: 0012, 0013, 0014

### Added (M8)
- Redis integration (docker-compose, client, health check)
- Structured JSON logging with correlation IDs
- Sliding window rate limiter (per-route limits)
- SecretProvider abstraction (env/file/composite)
- Git adapter hardening + input validation
- Security headers (CSP, HSTS, X-Frame-Options, Referrer-Policy, Permissions-Policy)
- CORS configuration

### Added (M7)
- User, Organization, Membership, Session models + migrations
- JWT token service with access/refresh tokens
- Auth middleware for all endpoints
- Role, Permission, RoleBinding models + seed roles
- Auth endpoints (setup, login, logout, refresh, me, password change)
- Agent model + agent token authentication

### Added (Frontend)
- Dashboard page with stats cards, recent projects, activity feed
- Project detail page with tabbed layout (Overview, Structure, Delivery, Quality, Audit, Reports)
- Create/edit form dialogs (EntityFormDialog for all entities)
- Structure page (components + modules with expand)
- Delivery page (features + task tables with search)
- Task detail sheet (slide-over with tabs: Details, AC, DoD, Subtasks)
- Quality page (stats cards, progress bars, quality gate)
- Audit timeline page (filterable timeline)
- Reports page (list, generate daily, export markdown)
- Health page (backend status with auto-refresh)
- Dark mode toggle (Sun/Moon/Monitor via next-themes)
- Pagination component + URL sync (all list pages)
- Board/Kanban view with status columns
- Command Palette (Cmd+K)
- Drag-and-drop for Board View (@dnd-kit)
- Git integration UI (providers, branches, commits)
- Global search (CommandPalette debounced)

## [0.8.0] - 2026-07-26

### Added (M6 — Reports & LLM)
- Daily report generation with markdown export
- LLM summary layer for reports
- LLM redaction for secrets in output

### Added (M5 — Frontend Foundation)
- React 19 + Vite + Tailwind CSS scaffold
- shadcn/ui (base-ui variant) component library
- TanStack Router + Query integration
- App Shell with Sidebar and TopBar
- Design system components (StatusBadge, PriorityDot, EmptyState, ErrorState, ConfirmDialog)
- TypeScript types, API client, and React Query hooks
- Lazy loading, 404 route, ErrorBoundary

### Added (M4 — MCP & CLI)
- MCP server scaffold with JSON-RPC endpoint
- MCP tools: project_list, project_get, task_list, task_get, feature_list, feature_get
- MCP write tools: feature_update, task_update
- Context pack generator
- CLI with project, task, status commands
- Dashboard Stats, Quality Stats, Audit List API endpoints

### Added (M3 — Git Read)
- Git read integration with local adapter
- GitHub REST API adapter
- Git branches and commits endpoints

## [0.4.0] - 2026-07-25

### Added (M2 — Structure, Delivery, Quality)
- Component and Module CRUD (structure context)
- Feature, Task, Subtask CRUD (delivery context)
- Acceptance criteria, DoD items, quality gate
- Quality stats endpoint

## [0.3.0] - 2026-07-24

### Added (M1 — Projects & RBAC)
- Project CRUD with pagination, filters, sorting
- RBAC placeholder models (User, Role, Permission)
- Shared pagination, entity ID, response schemas

## [0.2.0] - 2026-07-24

### Added (M0 — Foundation)
- Repository scaffold with agent docs, Docker, Makefile
- Health endpoint (GET /health)
- Config, logging setup, error taxonomy
- Database engine, session, Base, Alembic setup
- Audit event append-only model and AuditService

## [0.1.0] - 2026-07-24

### Added
- Initial project setup
