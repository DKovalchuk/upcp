---
name: flake-triage
description: Read a UPCP race run's findings.json and decide what each verdict means — clean, flake, env, probabilistic bug, bug — when to repeat, when to file a backlog task, and what never to call a bug. Use after any smoke or nightly hunt, and whenever a probe disagrees with itself between runs.
---

# Triaging a race run

The classifier already ranks a reproduced violation above environment noise
(`runner.classify`). Your job is to decide what to do with each verdict, not
to re-judge the codes.

## Verdicts

| Verdict | Meaning | Action |
|---|---|---|
| `clean` | oracle satisfied in every repeat | nothing; keep the probe |
| `flake` | violation seen, but below the reproduction threshold and not repeatable | re-run once with `--only`; if it stays flaky, the probe is unstable → tighten ids/barrier, do not file a bug |
| `env` | the run could not happen (health, login, 401/403, connection) | fix the stand or credentials; never counts as evidence |
| `probabilistic bug` | violation in a share of repeats (`2/5`, `3/5`) | real finding: keep `repro.sh`, file a `backlog` task with the run path |
| `bug` | violation in every repeat | same as above, highest priority |

One `env` repeat must never hide a reproduced violation — the classifier
outranks env for exactly this reason. If you see `env` with `0/5` while a
sibling run showed `3/5`, treat the environment as the anomaly.

## Order of reading

1. `verdict` and `reproducibility` (`3/5` = three violations in five repeats).
2. `detail` — the oracle's sentence, e.g. `O4: 2 server error(s) instead of a
   conflict ([500])`.
3. The raw observations: which codes, which ratio. A `403` is auth noise; a
   `500` is a candidate defect; a `409` where one winner was expected is a
   different bug (over-rejection).
4. `repro.sh` — it must reproduce standalone. If it needs the whole harness,
   the finding is not portable; say so.

## Before calling it a bug

- Reproduce outside the contour at least once (`repro.sh`, curl loop).
- Check the 500 for a `request_id` in the body and match the app log — since
  TASK-0303 the gate keeps app logs on failure.
- Confirm the endpoint is expected to reject (409), not to succeed
  (over-rejection is a bug too, in the other direction).
- If the only evidence is one observation out of many, it is a `flake`.

## Reporting

A finding report contains: hypothesis id, verdict + share, oracle sentence,
run directory (`tests/race/results/<run_id>/`), `repro.sh` path, the app log
line if the failure was a 500, and the suspected layer in plain words. No
guesses about implementation — you are the black box.

## Do not

- Re-run until green and call it clean.
- Promote a scenario to the permanent set without a confirmed finding
  (DESIGN-0036 D7 — promotion follows evidence).
- File a task per `flake` repeat: one task per confirmed hypothesis.
