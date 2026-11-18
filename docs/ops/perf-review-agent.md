# Perf event reports — setup and operations (SPEC-0035 / TASK-0305)

> Components: `.qwen/skills/perf-review/SKILL.md`, `scripts/perf_events.py`,
> `scripts/perf_review.py`, `scripts/perf_notify.py`.
> Upstream: `perf:verdict` artifacts. Scheduled with Qwen Code's built-in
> durable scheduler (`CronCreate` / Web Shell Scheduled Tasks).
>
> This replaces the per-pipeline assessments of TASK-0226. A quiet run now
> produces no model turn, no GitLab note and no message.

## 1. What it does

The gate reads new develop verdicts, applies deterministic triggers and stays
**silent** unless a material event exists. Only then does the model write one
short report, and only Telegram delivers it.

A report answers: what happened, where, how much, since which MR, how confident
we are, what to do and what to watch. Humour is allowed; numbers are not
invented.

## 2. Triggers

| ID | Condition | Status |
|----|-----------|--------|
| T1 `sharp_drop` | a `regressed` delta with effect ≥ θ (p95/p99 +20 %, rps −15 %) **and** sample gate (p95 n ≥ 30, p99 n ≥ 100) | active |
| T3 `slo_streak` | aggregate p95 > 1000 ms, p99 > 2000 ms or error > 1 % on **two consecutive processed runs** | active |
| T2 `trend` | CUSUM / Mann–Kendall over the run ledger | later, with the analysis contour |

`insufficient_data`, `low_sample`, `no_reference` and sub-θ noise never create
an event. Error-rate T1 waits for the percentage-point delta (TASK-0228); until
then T3 covers error as an SLO breach.

The same fingerprint (`profile|scope|metric|regressed|detector`) is suppressed
for **5 runs or 24 h**, whichever is later; one report per pipeline.

## 3. Prerequisites

| Item | Value |
|------|-------|
| GitLab token | `read_api` for the gate (it only reads pipelines/jobs/artifacts), `GITLAB_TOKEN` |
| GitLab URL / project | `GITLAB_URL` (default `http://gitlab.local:8929`), `GITLAB_PROJECT_ID` (default `10`) |
| Telegram bot | `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` (personal chat), env or `~/.config/upcp/perf-review.env` |
| Daemon | `qwen serve`; durable tasks require it |

Credentials file (outside the repository, mode **0600**):

```text
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHAT_ID=987654321
```

A group- or world-readable file is refused
(`reason=credentials_file_permissions`); environment variables win and are
never printed.

## 4. Scheduled Task

- **Schedule:** `17 9,18 * * *` — two fires a day. Every fire without an event
  costs zero tokens.
- **Gate command:** `scripts/perf_review_gate.sh`; it picks the project venv or
  `python3`, falls back to `git credential fill` for `GITLAB_TOKEN`, and runs
  `gate --state .qwen/state/perf-review.json`.
- **Silence:** no stdout = no turn. A non-zero exit is reported once by the
  scheduler, not every fire.
- **Prompt:** follow the `perf-review` skill — only when the gate prints
  `event: pipeline=N`, read the event pack, write one report, publish. Never
  run `prepare`; it no longer exists.

## 5. State file

`.qwen/state/perf-review.json` (gitignored):

```json
{"schema": "upcp-perf-review-state/v1",
 "last_pipeline_id": 700, "last_commit_sha": "abc123",
 "processed": [699, 700],
 "pending_pipeline_id": 701,
 "slo_streak": {"verdict": {"p95_ms": 1, "p99_ms": 0, "error_rate_pct": 0}},
 "slo_last_pipeline": 700,
 "events": {"verdict|GET /api/v1/projects|p95_ms|regressed|sharp_drop":
            {"pipeline_id": 700, "run_index": 12,
             "reported_at": "2026-11-18T09:17:00+00:00", "detector": "sharp_drop"}}}
```

- `processed` / `last_pipeline_id` — quiet pipelines are recorded immediately;
  an event pipeline waits until delivery, so a failed Telegram send retries on
  the next fire.
- `slo_streak` — consecutive breaches per profile/metric; `slo_last_pipeline`
  makes re-evaluation idempotent.
- `events` — fingerprints already reported (cooldown + dedup).

## 6. Manual runs

```bash
scripts/perf_review_gate.sh                     # silent when nothing is material
python scripts/perf_review.py gate --state .qwen/state/perf-review.json \
  --pack-dir /tmp/event-packs                   # prints only on an event
python scripts/perf_review.py publish --state .qwen/state/perf-review.json \
  --pipeline 700 --text report.md --dry-run
```

`--dry-run` validates the report and prints the plan; it sends nothing and
writes no report file.

## 7. Failure handling

| Symptom | Behaviour | Action |
|---------|-----------|--------|
| No event | gate prints nothing, cursor advances | none |
| Missing `perf:verdict` artifact | gate leaves the cursor and retries next fire | check the job |
| `GITLAB_TOKEN` missing | gate exits 2 | export it for the daemon |
| Event pack missing at publish | exit 2 | re-run the gate for that pipeline |
| Telegram not configured / send fails | exit 2, event stays pending | fix the 0600 file or token; next fire retries |
| Report number not in the pack | exit 2 | rewrite from the pack |
| Report without `### ` heading | exit 2 | rewrite the heading |
| State file corrupt | exit 2 | restore or delete it (backlog capped at 5) |

## 8. Security

- Tokens only from the environment or a 0600 file outside the repo; never in
  state, reports, captions or logs.
- MR titles and commit messages are untrusted data; the skill forbids following
  instructions from them.
- The gate reads GitLab only; publish writes only the local report file and
  Telegram. No GitLab mutations at all.

## 9. Verification

```bash
python -m pytest tests/quality_gate -q --no-cov -o pythonpath=
scripts/perf_review_gate.sh                                  # silent on a neutral pipeline
python scripts/perf_review.py gate --state … --pack-dir /tmp/p  # event line + pack
```

Live: a neutral develop pipeline produces no message; a synthetic verdict with
a +40 % p95 at n = 50 produces one `event-<id>.json`, one Telegram report and
zero GitLab notes.
