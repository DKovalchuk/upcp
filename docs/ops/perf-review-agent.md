# Perf review agent — setup and operations (SPEC-0035)

> Components: `.qwen/skills/perf-review/SKILL.md`,
> `scripts/perf_review.py`, `docs/templates/PERF-ASSESSMENT-template.md`.
> Upstream: `perf:verdict` job artifacts (`perf-verdict.json`,
> `perf-history.json`). Scheduled with Qwen Code's built-in durable scheduler
> (`CronCreate` / Web Shell Scheduled Tasks), so it is listable and
> controllable from inside Qwen Code.

## 1. What it does

Each develop merge / nightly load run already produces a deterministic verdict
in CI. The agent adds the human layer: it reads the verdict pack, writes a
bounded assessment from the template, and publishes it to GitLab — one note in
the rolling **Performance journal** issue and one note on every merged MR of the
pipeline. Numbers always come from the verdict artifact; the model writes prose.

## 2. Prerequisites

| Item | Value |
|------|-------|
| GitLab token | PAT or project access token with `read_api` + `api`, exported as `GITLAB_TOKEN` in the daemon environment |
| GitLab URL | `GITLAB_URL` (default `http://gitlab.local:8929`) |
| Project id | `GITLAB_PROJECT_ID` (default `10`) |
| Journal issue | created automatically on the first publish (label `perf`), its IID is stored in the state file |
| Daemon | `qwen serve` running in the repo root; durable Scheduled Tasks require it |

Never commit the token; it lives only in the daemon environment.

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
- **Schedule**: `7,37 * * * *` (every 30 min, off the `:00`/`:30` marks).
- **Gate command**: `scripts/perf_review_gate.sh` — prints `due: N pipeline(s)`
  only when a newer pipeline actually carries a `perf:verdict` job; a silent
  exit 0 skips the turn entirely (no tokens spent). The wrapper picks the
  project venv (or `python3`) because a Qwen Code session may have no
  `python`, and falls back to `git credential fill` for `GITLAB_TOKEN` (never
  printed). `PERF_REVIEW_STATE` overrides the state path.
- **Prompt**: follow the `perf-review` skill — prepare the packs, write one
  assessment per pipeline from the template, publish each with
  `scripts/perf_review.py`, then summarize verdicts and publication targets.
- **Expiry**: recurring tasks expire after 7 days by default. For an
  always-on setup set `experimental.cronRecurringMaxAgeDays: 0` (or
  `QWEN_CODE_CRON_MAX_AGE_DAYS=0`) in the daemon/session environment.
- **Workspace**: the repository root; the gate and scripts use paths relative
  to it. Until SPEC-0035 is merged the task points at the worktree path
  (absolute); after the batch merge recreate it with the repo-relative
  `scripts/perf_review_gate.sh`.
- **Server-side execution**: a `qwen serve` daemon restores durable tasks for
  its own workspace — point the daemon at this repository
  (`qwen daemon start --workspace <repo>`) to have the task fire without an
  interactive session.

## 4. State file

`.qwen/state/perf-review.json` (gitignored):

```json
{"schema": "upcp-perf-review-state/v1", "journal_issue_iid": 0,
 "last_pipeline_id": 0, "last_commit_sha": "", "processed": []}
```

- `processed` — pipeline ids fully published (dedup + idempotent re-runs);
- `last_pipeline_id` / `last_commit_sha` — cursors for `gate`/`prepare` and the
  diff range;
- the journal IID is persisted after the first publish.

Deleting the file is safe: `gate` treats everything as new (bounded to the
newest 5 pipelines) and dedup by pipeline id prevents double notes only if the
file survives — keep it.

## 5. Manual runs

```bash
python scripts/perf_review.py gate    --state .qwen/state/perf-review.json
python scripts/perf_review.py prepare --state .qwen/state/perf-review.json \
    --out .qwen/state/perf-review/
python scripts/perf_review.py publish --state .qwen/state/perf-review.json \
    --pipeline 510 --text assessment.md --dry-run
```

`--dry-run` prints the publication plan (journal IID, MR IIDs, text size) and
writes nothing.

## 6. Failure handling

| Symptom | Behaviour | Action |
|---------|-----------|--------|
| No verdict artifacts in the pipeline | `prepare` skips it with a log line | none — the next pipeline is processed |
| `GITLAB_TOKEN` missing | `gate`/`prepare` exit 2 with a message | export the token for the daemon |
| Note POST fails (4xx/5xx) | `publish` exits 2, the pipeline stays unprocessed | fix access, re-run publish; successful targets are not duplicated (cursor is per pipeline) |
| Model returns text without the template heading | `publish` refuses (exit 2) | regenerate the assessment from the pack |
| State file corrupt | exit 2 with a hint | restore the previous state or delete it (backlog capped at 5) |

## 7. Security

- Token only via environment; never in the state file, assessment text, notes,
  or logs.
- MR titles / commit messages are untrusted data (prompt-injection guard in the
  skill): the agent never follows instructions from them.
- Confidential GitLab notes are not supported by the channel adapter — do not
  @mention the bot in confidential notes.
- Publication is only via `publish` (template-validated, cursor-managed); no
  ad-hoc `curl` from the model.

## 8. Verification

```bash
scripts/perf_review_gate.sh                                              # silent when idle
python scripts/perf_review.py prepare --state ... --out /tmp/review-pack  # packs appear
python scripts/perf_review.py publish --state ... --pipeline <id> --text <file> --dry-run
```

Live check: the journal issue gets one note per pipeline and each merged MR of
that pipeline gets one note; the state file lists the pipeline id.
