# TASK-0226 — Perf alerts: report file, GitLab issue, Telegram digest

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md` (R6 reporting)
**Design:** this file (`## Design`) — standard level
**Status:** done (Telegram live send pending the 0600 credentials file)
**Level:** standard (behaviour change, 1 context — perf tooling, 6 files)
**Branch:** `feature/TASK-0226-perf-notify`
**Created:** 2026-11-14

## Goal

Make the perf review **cost less and speak up when it matters**:

1. run twice a day instead of every 30 minutes (operational, already applied);
2. always leave a report file per pipeline;
3. push a notification to Telegram and GitLab **only** when the verdict is
   `regressed` or a regression is new relative to the previous processed run;
4. let the written assessment be free-form prose (humour welcome) while every
   number still comes from the verdict pack.

## Non-goals

- No change to `perf:verdict`, thresholds, history or the gate (SPEC-0035).
- No model-side decision about what is "interesting" — triggers are code.
- No new Python dependency (httpx only).
- No weekly digest / Grafana alerting (possible follow-up).

## Design

### Current state

- `.qwen/skills/perf-review/SKILL.md` + `scripts/perf_review.py`:
  `gate` → `prepare` → model writes an assessment → `publish` posts one note
  to the journal issue and one note per merged MR; state lives in
  `.qwen/state/perf-review.json` (`processed`, cursors, journal IID).
- `publish` has no notion of alerting and no report artifact: the text exists
  only as GitLab notes. Nothing reaches Telegram.
- Trigger data already exists in the pack: `verdict.verdict` and
  `verdict.deltas[].status/metric/scenario`.
- Durable task `a41025qb` now fires `17 9,18 * * *` with gate
  `scripts/perf_review_gate.sh` (silent unless a new pipeline carries a
  successful `perf:verdict`).

### Target components

New module `scripts/perf_notify.py` (keeps `perf_review.py` under the 300-line
budget):

```python
ALERT_SCHEMA = "upcp-perf-alert/v1"

def regression_keys(verdict: dict) -> list[str]        # "scenario|metric"
def evaluate(pack: dict, state: dict) -> dict | None    # alert or None
def build_caption(pipeline_id, verdict, alert) -> str   # <= 1024 chars
def telegram_credentials(environ=None) -> tuple[str, str] | None
def send_telegram(creds, caption, document: Path, transport=None) -> int
def ensure_alert_issue(client, project, pipeline_id, verdict, alert,
                       pipeline_url) -> int              # issue IID
```

`scripts/perf_review.py` gains a post-publish step:

- `publish` writes the assessment to
  `.qwen/state/perf-review/pipeline-<id>.report.md`;
- loads the pack from `--pack` (default
  `.qwen/state/perf-review/pipeline-<id>.json`, else refetched by jobs API);
- calls `perf_notify` after the notes succeed (never before — no alert for an
  unpublished assessment);
- records `regression_keys`, `regression_profile`, `regression_pipeline_id`
  and `alerts[pipeline_id]` in the state file;
- notification failures never change the publish exit code and never unmark a
  pipeline as processed (`event=perf_notify ...` lines instead).

### Triggers (deterministic)

```text
reasons = []
if verdict["verdict"] == "regressed":              reasons += ["verdict_regressed"]
new = keys(verdict) - state.regression_keys        # only when profiles match
if new:                                            reasons += ["new_regression"]
alert = len(reasons) > 0
```

- `keys` = `f"{delta['scenario']}|{delta['metric']}"` for
  `delta["status"] == "regressed"`.
- Comparison uses the **last processed pipeline** (`state.regression_keys`);
  with no history, every regression is new (first run alerts only if the
  verdict itself is `regressed`).
- If `pack["profile"] != state.regression_profile`, the sets are not
  comparable: all regressions count as new (`reason="new_regression"`).
- `insufficient_data`, `no_reference` and publish failures do **not** alert
  (user's choice); they stay visible in the run summary and the report.

### Delivery

| Channel | Behaviour |
|---------|-----------|
| Report file | always `.qwen/state/perf-review/pipeline-<id>.report.md` |
| GitLab issue | on alert: `POST /issues` — title `Perf regression — pipeline #<id>`, labels `perf,perf-alert`, `assignee_ids: [PERF_ALERT_ASSIGNEE or 4]`, body = verdict, reasons, top new regressions, pipeline link, journal link, `@dmitry.kovalchuk` mention |
| Telegram | on alert: `sendDocument` to `TELEGRAM_CHAT_ID` with the `.md` file, caption = deterministic one-liner (≤1024 chars, plain text, no `parse_mode` to avoid MarkdownV2 400s) |
| Idle run | no issue, no Telegram — notes only, as today |

Credentials: `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` from the environment,
else from `~/.config/upcp/perf-review.env` (`KEY=VALUE`, file mode 0600).
Missing credentials are not an error: `event=perf_notify skipped
reason=telegram_not_configured`.

### Data (state file, additive)

```json
{"regression_profile": "verdict",
 "regression_pipeline_id": 680,
 "regression_keys": ["GET /api/v1/projects|p95_ms"],
 "alerts": {"680": {"verdict": "regressed",
                    "reasons": ["verdict_regressed", "new_regression"],
                    "gitlab_issue_iid": 5, "telegram": "sent"}}}
```

`alerts` is the dedup record: a re-run of a published pipeline posts notes
nothing, and re-sends nothing.

### Decisions

- **D1** Triggers live in Python, not in the prompt: reproducible, free,
  independent of model drift.
- **D2** "New regression" compares metric keys with the last processed run,
  not percentages (a stable 25 % regression is not "news" every run).
- **D3** One issue per alerting pipeline (not a rolling issue): each alert
  pings the assignee and is individually closable.
- **D4** Telegram gets the report **file**, the issue gets the text: notes
  cannot attach files, Telegram cannot render long tables.
- **D5** Alerting is best-effort and ordered after publication; a Telegram
  outage must never eat an assessment.
- **D6** Report format is free-form narrative permitted to be funny; the only
  contract is the `### ` heading (note validation) plus "numbers only from
  the pack".
- **D7** `perf_notify.py` is a separate module (testable in isolation,
  `perf_review.py` stays < 300 lines).

### Alternatives rejected

- Model decides the alert (`prompt: notify if interesting`) — non-deterministic,
  costs tokens on every run, silent drift.
- GitLab webhook → external receiver — needs infrastructure that does not exist.
- Weekly digest only — too slow for a regression that lands on `develop`.
- Telegram text instead of a file — loses the report the user asked to attach.

### Sequences

Main: `publish` → notes (journal, MRs) → report file → `evaluate` →
alert? → issue + `sendDocument` → state update → summary line
`event=perf_notify pipeline=… alert=true channels=gitlab,telegram`.

Failures: issue POST 4xx → `event=perf_notify failed channel=gitlab`,
Telegram still attempted; Telegram 4xx/timeout → `failed channel=telegram`,
publish exit stays 0; credentials absent → `skipped`; verdict pack missing →
`skipped reason=no_pack` (notes still published).

### Observability / security / config

- Events (stdout, structured): `perf_notify` started/sent/skipped/failed with
  pipeline id, channels, reasons; never the token, chat id or full URL.
- Secrets: env or 0600 file only; the file is outside the repo; `.gitignore`
  already covers `.qwen/*`.
- Untrusted input: MR titles/commit messages are data; the skill keeps the
  injection guard; the report is attached as-is.
- Config: `PERF_ALERT_ASSIGNEE` (default `4`, `dmitry.kovalchuk`),
  `PERF_ALERT_MENTION` (default `@dmitry.kovalchuk`),
  `PERF_REVIEW_STATE`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.

### Refactoring / rollout / rollback

- `perf_review.py` keeps gate/prepare/publish; new `perf_notify.py` ~150
  lines; no refactor of the publish path beyond one call and state fields.
- Rollout: merge → put `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` into
  `~/.config/upcp/perf-review.env` (0600) → manual `publish --dry-run` on the
  newest pipeline → live run at 18:17.
- Rollback: revert the commit; the scheduled task and notes keep working
  (state fields are ignored by the old code).

## Acceptance Criteria

- [x] **AC1** `evaluate` alerts on `verdict == "regressed"` even with no
  history.
- [x] **AC2** `evaluate` alerts when a regression key is absent from the last
  processed run; no alert when the same keys repeat and the verdict is
  `neutral`.
- [x] **AC3** A profile change makes all current regressions `new_regression`.
- [x] **AC4** On alert, `publish` posts one issue with labels `perf,perf-alert`
  and the configured assignee, and sends one Telegram `sendDocument` with the
  report file and a caption ≤1024 chars.
- [x] **AC5** Without alert, no issue and no Telegram message; notes are
  unchanged.
- [x] **AC6** Missing Telegram credentials skip only Telegram
  (`event=perf_notify skipped`), publish still exits 0.
- [x] **AC7** Telegram failure (4xx/5xx) keeps exit 0, notes published, state
  records the failure.
- [x] **AC8** Re-running `publish` for the same pipeline sends nothing twice.
- [x] **AC9** The report file exists at
  `.qwen/state/perf-review/pipeline-<id>.report.md` for every published
  pipeline.
- [x] **AC10** A free-form assessment (prose, no tables, humour) passes
  validation as long as it starts with `### `; numbers still come only from
  the pack (skill rule).

## Tests (red first)

`tests/quality_gate/test_perf_notify.py` (new, MockTransport):

- T1 `regression_keys` extracts `scenario|metric` for `regressed` deltas only.
- T2 alert on verdict regressed, no history.
- T3 no alert for neutral + no new keys; no alert for repeated keys.
- T4 new key against `regression_keys` ⇒ `new_regression`; profile change ⇒
  all new.
- T5 `publish` on alert: issue POST payload (labels, assignee, mention) +
  `sendDocument` multipart with the report file; caption bound.
- T6 no alert ⇒ zero POSTs to issues/telegram; journal + MR notes still sent.
- T7 credentials absent ⇒ telegram skipped, exit 0.
- T8 telegram 5xx ⇒ exit 0, notes published, `event=perf_notify failed`.
- T9 rerun ⇒ no duplicate issue/message.
- T10 report file written for a published pipeline.
- T11 free-form text with `### ` accepted; text without heading rejected
  (existing behaviour kept).

Boundary: caption truncation at 1024, empty `deltas`, `no_reference`-only
verdict, state file without the new keys (backward compatible).

## Verification

```bash
python -m pytest tests/quality_gate -q
scripts/perf_review_gate.sh                      # silent when idle
python scripts/perf_review.py publish --state .qwen/state/perf-review.json \
  --pipeline <id> --text <report.md> --dry-run    # no issue, no Telegram
```

Live: next alerting pipeline produces one issue, one Telegram message with the
`.md` file, and `alerts[<id>]` in the state file.

## As-built (2026-11-14)

- MR **!160** merged into `develop`, `merge_commit c5ec4330`, MR pipeline
  #683 green.
- Red: `ImportError: cannot import name 'perf_notify' from 'scripts'`.
  Green: `tests/quality_gate` — **67 passed** (`-o pythonpath=`), ruff clean.
- Live run on pipeline **#681** (commit `9922826992de`, verdict `regressed`,
  reference `rolling_median`/2 samples): journal note + MR !159 note posted,
  report file written, **alert issue #3**
  (`Perf regression — pipeline #681`, labels `perf,perf-alert`, assignee
  `dmitry.kovalchuk`) created; Telegram skipped —
  `reason=telegram_not_configured`. State:
  `alerts["681"] = {verdict: regressed, reasons: [verdict_regressed],
  gitlab: issue:3, telegram: skipped}`.
- AC4 is covered by T5 (mocked `sendDocument` with the report file and a
  bounded caption); the live Telegram send happens on the next alerting
  pipeline once `~/.config/upcp/perf-review.env` exists (0600).
- Schedule: durable task `4eeyyzil`, `17 9,18 * * *`, gate
  `scripts/perf_review_gate.sh` (worktree kept at `origin/develop`).
- Deviation from the design: none. The publish hook lives in
  `perf_notify.handle_publish` (D7) instead of inline in `perf_review.py`,
  keeping both modules small.

## Design gate

Approved: Dmitry 2026-11-14 — "Утверждаю." (Telegram: personal chat with the bot)
