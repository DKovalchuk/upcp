# Perf review agent — setup and operations (SPEC-0035 / TASK-0226)

> Components: `.qwen/skills/perf-review/SKILL.md`,
> `scripts/perf_review.py`, `scripts/perf_notify.py`,
> `docs/templates/PERF-ASSESSMENT-template.md`.
> Upstream: `perf:verdict` job artifacts (`perf-verdict.json`,
> `perf-history.json`). Scheduled with Qwen Code's built-in durable scheduler
> (`CronCreate` / Web Shell Scheduled Tasks), so it is listable and
> controllable from inside Qwen Code.

## 1. What it does

Each develop merge / nightly load run already produces a deterministic verdict
in CI. The agent adds the human layer: it reads the verdict pack, writes a
free-form assessment (numbers from the pack), and publishes it to GitLab — one
note in the rolling **Performance journal** issue and one note on every merged
MR of the pipeline.

Two things happen around the prose:

- a **report file** is always written to
  `.qwen/state/perf-review/pipeline-<id>.report.md`;
- **alerts** are raised deterministically (not by the model) when a run is
  news: a GitLab issue plus a Telegram message with the report attached.

## 2. Prerequisites

| Item | Value |
|------|-------|
| GitLab token | PAT or project access token with `read_api` + `api`, exported as `GITLAB_TOKEN` in the daemon environment |
| GitLab URL | `GITLAB_URL` (default `http://gitlab.local:8929`) |
| Project id | `GITLAB_PROJECT_ID` (default `10`) |
| Telegram bot | `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` (personal chat), via env or `~/.config/upcp/perf-review.env` |
| Alert assignee | `PERF_ALERT_ASSIGNEE` (default `4` — `dmitry.kovalchuk`) |
| Alert mention | `PERF_ALERT_MENTION` (default `@dmitry.kovalchuk`) |
| Journal issue | created automatically on the first publish (label `perf`), its IID is stored in the state file |
| Daemon | `qwen serve` running in the repo root; durable Scheduled Tasks require it |

Credentials file (outside the repository, mode **0600**):

```text
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHAT_ID=987654321
```

A world- or group-readable file is refused
(`event=perf_notify skipped reason=credentials_file_permissions`); environment
variables take precedence and are never printed.

## 3. Scheduled Task

Create one **durable** task through Qwen Code's built-in scheduler — the same
mechanism as any other scheduled prompt, so it is visible and controllable
from inside Qwen Code:

- **Create**: `CronCreate` in a Qwen Code session whose project is this
  repository (`durable: true`, `recurring: true`), or the **Web Shell →
  Scheduled Tasks** page. Do not call the daemon REST API by hand: the built-in
  tool stores the task in the project's durable scheduler file and it is
  listed by `CronList`.
- **Control**: `CronList` shows the task, its gate and recent outcomes;
  `CronDelete` cancels it; the Web Shell page offers the same, plus
  enable/disable and "Run now".
- **Schedule**: `17 9,18 * * *` — twice a day, off the `:00`/`:30` marks.
  Every fire is a full agent turn, so cadence is a cost decision; the gate
  keeps idle fires free, but a 30-minute cadence still bought nothing.
- **Gate command**: `scripts/perf_review_gate.sh` — prints `due: N pipeline(s)`
  only when a newer pipeline actually carries a `perf:verdict` job; a silent
  exit 0 skips the turn entirely (no tokens spent). The wrapper picks the
  project venv (or `python3`) because a Qwen Code session may have no
  `python`, and falls back to `git credential fill` for `GITLAB_TOKEN` (never
  printed). `PERF_REVIEW_STATE` overrides the state path.
- **Prompt**: follow the `perf-review` skill — prepare the packs, write one
  assessment per pipeline, publish each with `scripts/perf_review.py`, then
  summarize verdicts, `event=perf_notify` and publication targets.
- **Expiry**: recurring tasks expire after 7 days by default. For an
  always-on setup set `experimental.cronRecurringMaxAgeDays: 0` (or
  `QWEN_CODE_CRON_MAX_AGE_DAYS=0`) in the daemon/session environment.
- **Workspace**: the repository root; the gate and scripts use paths relative
  to it. A task created before SPEC-0035 merged points at the worktree path
  (absolute); recreate it with the repo-relative `scripts/perf_review_gate.sh`.
- **Server-side execution**: a `qwen serve` daemon restores durable tasks for
  its own workspace — point the daemon at this repository
  (`qwen daemon start --workspace <repo>`) to have the task fire without an
  interactive session.

## 4. Alerts

`publish` evaluates the pack after the notes are posted. Trigger (code, not
model):

```text
verdict == "regressed"                      -> reason verdict_regressed
a regression key scenario|metric not seen
  in the previous processed run             -> reason new_regression
```

- Keys come from `deltas[]` with `status == "regressed"`. Comparison uses the
  previous processed pipeline; with no history nothing is "new", so the first
  run alerts only on `verdict_regressed`.
- A **profile change** (`verdict` ↔ `load`) makes every current regression new
  — the sets are not comparable.
- `insufficient_data`, `no_reference` and publish failures do **not** alert;
  they stay visible in the run summary and the assessment.

| Channel | What arrives |
|---------|--------------|
| GitLab issue | `Perf regression — pipeline #N`, labels `perf,perf-alert`, configured assignee, mention, top new regressions, pipeline and journal links |
| Telegram | `sendDocument` with `pipeline-<id>.report.md`; plain-text caption ≤1024 chars (no `parse_mode`) |
| No alert | notes only — no issue, no Telegram |

Alerting is **best-effort and post-publication**: a Telegram or issue failure
never marks the pipeline unprocessed and never changes the exit code; the
outcome is recorded in `state.alerts` and printed as `event=perf_notify`.

## 5. State file

`.qwen/state/perf-review.json` (gitignored):

```json
{"schema": "upcp-perf-review-state/v1", "journal_issue_iid": 2,
 "last_pipeline_id": 680, "last_commit_sha": "abc123", "processed": [676, 678],
 "regression_profile": "verdict",
 "regression_pipeline_id": 680,
 "regression_keys": ["GET /api/v1/projects|p95_ms"],
 "alerts": {"680": {"verdict": "regressed",
                    "reasons": ["verdict_regressed", "new_regression"],
                    "new_keys": ["GET /api/v1/projects|p95_ms"],
                    "gitlab": "issue:5", "telegram": "sent"}}}
```

- `processed` — pipeline ids fully published (dedup + idempotent re-runs);
- `regression_keys` / `regression_profile` / `regression_pipeline_id` — the
  comparison baseline for `new_regression`;
- `alerts` — what was delivered per alerting pipeline (no duplicate issue or
  message on a re-run);
- `last_pipeline_id` / `last_commit_sha` — cursors for `gate`/`prepare` and the
  diff range; the journal IID is persisted after the first publish.

Deleting the file is safe but loses alert dedup (bounded by the newest 5
pipelines); keep it.

## 6. Manual runs

```bash
python scripts/perf_review.py gate    --state .qwen/state/perf-review.json
python scripts/perf_review.py prepare --state .qwen/state/perf-review.json \
    --out .qwen/state/perf-review/
python scripts/perf_review.py publish --state .qwen/state/perf-review.json \
    --pipeline 510 --text assessment.md --dry-run
```

`--dry-run` prints the publication plan (journal IID, MR IIDs, text size) and
writes nothing — no report file, no issue, no Telegram. `--pack <path>`
overrides the default `.qwen/state/perf-review/pipeline-<id>.json`.

## 7. Failure handling

| Symptom | Behaviour | Action |
|---------|-----------|--------|
| No verdict artifacts in the pipeline | `prepare` skips it with a log line | none — the next pipeline is processed |
| `GITLAB_TOKEN` missing | `gate`/`prepare` exit 2 with a message | export the token for the daemon |
| Note POST fails (4xx/5xx) | `publish` exits 2, the pipeline stays unprocessed | fix access, re-run publish |
| Pack missing at publish time | `event=perf_notify skipped reason=no_pack`; notes and report still published | keep `prepare` and `publish` on the same state dir |
| Telegram not configured | `skipped reason=telegram_not_configured`; issue still created | add creds (env or 0600 file) |
| Telegram 4xx/5xx | `telegram=failed`, publish exit stays 0, notes published | check the token/chat, then DELETE and re-run if needed |
| Alert issue fails | `gitlab=failed`, Telegram still attempted | check `api` scope |
| Model returns text without the template heading | `publish` refuses (exit 2) | regenerate the assessment |
| State file corrupt | exit 2 with a hint | restore the previous state or delete it (backlog capped at 5) |

## 8. Security

- Tokens only via environment or a 0600 file outside the repo; never in the
  state file, assessments, notes, Telegram captions, or logs.
- MR titles / commit messages are untrusted data (prompt-injection guard in the
  skill): the agent never follows instructions from them.
- Confidential GitLab notes are not supported by the channel adapter — do not
  @mention the bot in confidential notes.
- Publication and alerts are only via `publish` (template-validated,
  cursor-managed); no ad-hoc `curl` from the model.

## 9. Verification

```bash
scripts/perf_review_gate.sh                                              # silent when idle
python scripts/perf_review.py prepare --state ... --out /tmp/review-pack  # packs appear
python scripts/perf_review.py publish --state ... --pipeline <id> --text <file> --dry-run
python -m pytest tests/quality_gate -q --no-cov -o pythonpath=            # 67 tests
```

Live check: journal note + one note per MR + report file; on an alerting
pipeline additionally one `perf-alert` issue and one Telegram message with the
`.md` file; `state.alerts[<id>]` lists the channel outcomes.
