# TASK-0305 — Event-only perf reports (Telegram, strict trigger + SLO streak)

**Spec:** `specs/SPEC-0035-quality-gate-perf-assessment.md` (R6 reporting, revised)
**Design:** this file (`## Design`) — standard level
**Status:** done (2026-11-18)
**Level:** standard (behaviour change, perf tooling, ~7 files)
**Branch:** `feature/TASK-0305-event-reports`
**Created:** 2026-11-18
**Supersedes:** TASK-0226 delivery behaviour (per-pipeline reports + GitLab notes)

## Goal

Stop writing a perf assessment for every develop pipeline. A report exists only
when the code detects a **material deviation**, and it goes to **Telegram**
only, in live language, with enough context to decide what to do.

Quiet run = zero model calls and zero messages. That is the normal state.

## Non-goals

- Trend detection (CUSUM/Mann–Kendall) and the run ledger — the analysis
  contour; T2 lands there.
- Changing `perf:verdict` thresholds or the verdict engine (TASK-0228).
- GitLab journal/MR notes: they are the noise this task removes.
- A dashboard; Grafana owns live series.

## Design

### Current state (verified 2026-11-18)

`perf:verdict` writes `perf-verdict.json` per pipeline. The scheduled task's
gate wakes the model whenever a new pipeline carries a verdict; `publish` then
posts one journal note and one note per merged MR, and `perf_notify` raises a
GitLab issue plus a Telegram message when `verdict == regressed` or a
regression key is new. Result: a report per pipeline, even when nothing
happened, plus GitLab notes nobody asked for.

### Trigger (deterministic, code only)

An **event** is one of:

| ID | Condition | Available today |
|----|-----------|-----------------|
| T1 `sharp_drop` | a `deltas[]` entry with `status=regressed`, effect ≥ θ (p95/p99 +20 %, rps −15 %, error +0.5 п.п.) **and** a sample gate (p95 n ≥ 30, p99 n ≥ 100, error n ≥ 100 or ≥ 5 failures) | yes (`scenarios[]` carries `total_requests`) |
| T3 `slo_streak` | aggregate p95 > 1000 ms, p99 > 2000 ms or error_rate > 1 % on **two consecutive processed runs** of the same profile | yes (`aggregate`) |
| T2 `trend` | CUSUM/MK over the ledger | later, with the analysis contour |

`insufficient_data`, `low_sample`, `no_reference` and noise below θ never
create an event. A single SLO breach is remembered in the state but does not
notify; the second consecutive one does.

### Event identity and budget

- `fingerprint = profile | scenario | metric | direction | detector`.
- `state.events[fingerprint] = {pipeline_id, reported_at}`; the same event is
  not re-reported for **5 runs or 24 h**, whichever is later.
- At most **one report per pipeline** and **one model call per gate fire**; a
  batch of events is one report with sections, not N messages.

### Flow

```text
scheduled task gate (no model)
  gate --state … --pack-dir …
    for each new pipeline with a successful perf:verdict:
      fetch verdict artifact → pack (bounded)
      evaluate T1/T3 → events
      ALWAYS record baseline + SLO streak + cursor in state
      if events: write event-<pipeline>.json, print "event: pipeline=N …"
      else: print nothing, exit 0
  silent gate ⇒ no turn, no tokens

model turn (only on event)
  read event-<pipeline>.json → write ONE live-language report
  publish --state … --pipeline N --text report.md
    validate heading + numbers are from the pack
    write .qwen/state/perf-review/event-<N>.report.md
    sendTelegram(document + caption)   ← the only delivery
    mark the event fingerprints reported
```

Removed: `prepare`, journal issue, MR notes, GitLab issue creation.

### Token economy

- Detection, thresholds, baselines, SLO streak: code, zero tokens.
- Model sees one bounded pack: events, aggregate, top deltas, merged MRs,
  diffstat — no 747-scenario dump.
- One call per event batch; deterministic fallback text if the model fails
  (report still delivered, marked `fallback: true`).
- Gate is silent on quiet runs, so the scheduled task costs nothing.

### Files

- new `scripts/perf_events.py` — trigger rules, fingerprints, cooldown, SLO
  streak, bounded event pack;
- `scripts/perf_review.py` — `gate` evaluates events and always advances the
  state; `publish` sends Telegram only; `prepare` removed;
- `scripts/perf_notify.py` — trimmed to credentials + `send_telegram`
  (issue/notes code removed);
- `tests/quality_gate/test_perf_events.py` (new), `test_perf_review_scripts.py`
  and `test_perf_notify.py` updated;
- `.qwen/skills/perf-review/SKILL.md`, `docs/ops/perf-review-agent.md`,
  `CHANGELOG.md`.

## Acceptance Criteria

- [x] **AC1** A quiet run (no event) makes the gate print nothing, advances the
  cursor/SLO streak, and never wakes the model.
- [x] **AC2** T1 fires only when both the effect θ and the sample gate pass; a
  5 % change or n = 8 does not.
- [x] **AC3** T3 fires on the second consecutive SLO-breach run, not the first.
- [x] **AC4** The same fingerprint is not re-reported within 5 runs / 24 h; one
  report per pipeline.
- [x] **AC5** `publish` writes the report file and sends Telegram; it makes
  **no** GitLab API writes (no issue, no notes).
- [x] **AC6** Missing Telegram credentials or a Telegram failure exit non-zero
  with a clear message; the event stays unreported for the next fire.
- [x] **AC7** The report keeps the `### ` heading contract and every number is
  present in the event pack (validator).
- [x] **AC8** `tests/quality_gate` green; ruff clean.

## Tests (red first)

`tests/quality_gate/test_perf_events.py`:

- T1 T1 event above θ with n ≥ 30; no event at 5 % or n = 8.
- T2 T1 ignores `low_sample` and `insufficient_data` deltas.
- T3 SLO streak: first run → no event, state streak = 1; second → event.
- T4 SLO resets when a run is inside budget.
- T5 cooldown: same fingerprint within 5 runs → no event; after 6 → event.
- T6 event pack is bounded and carries `events[]`, `aggregate`, `mrs`.

`tests/quality_gate/test_perf_review_scripts.py`:

- T7 quiet gate: no stdout, state advanced, no pack files.
- T8 event gate: writes `event-<id>.json`, prints one line.
- T9 publish: Telegram called, **zero** GitLab POSTs, report file written.
- T10 publish without credentials → exit 2, no state marking.

## Verification

```bash
python -m pytest tests/quality_gate -q --no-cov -o pythonpath=
scripts/perf_review_gate.sh            # silent after a neutral pipeline
python scripts/perf_review.py publish --state … --pipeline … --text … --dry-run
```

Live: a neutral develop pipeline produces no message; a synthetic verdict with
a +40 % p95 at n = 50 produces one Telegram report and no GitLab note.

## As-built (2026-11-18)

- Red: `tests/quality_gate` — 2 event-test failures (SLO fixture, bounded pack
  fixture), then green after the fixtures were corrected; the CLI tests were
  rewritten for the new contract.
- Green: **83 passed** (`-o pythonpath=`), ruff clean.
- `scripts/perf_events.py`: T1 sharp drop (θ + sample gate) and T3 SLO streak,
  fingerprints, 5-run/24-h cooldown, bounded event pack, caption.
- `perf_review.py`: `gate` evaluates events and always advances the state;
  quiet runs print nothing; event runs write one pack and keep the cursor until
  delivery. `publish` validates heading + numbers, writes the report file and
  sends Telegram only — zero GitLab writes. `prepare` removed.
- `perf_notify.py` reduced to credentials + one `sendDocument`.
- Skill and `docs/ops/perf-review-agent.md` rewritten for the event flow.
- Deviation: T1 for `error_rate` is deferred until the percentage-point delta
  (TASK-0228) lands; T3 covers error as an SLO breach meanwhile.

## Design gate

Approved: Dmitry 2026-11-18 — "Давай, делай." + trigger choice
"Строгий + SLO два прогона" (2026-11-18).
