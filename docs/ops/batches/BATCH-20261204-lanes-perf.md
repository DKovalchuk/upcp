# BATCH-20261204-lanes-perf — lane ownership of backend, concurrency oracle

**Area / spec:** `TASK-0304` (lanes) + `TASK-0232` (SPEC-0035 perf)
**Rationale (one sentence):** two small, already-approved MRs that touch no
product path and share `parallel/lanes.yaml`; batching keeps one heavy develop
pipeline for both.
**Develop baseline:** `c18f19b9` (2026-12-04, includes the opentelemetry pin)
**Batch branch:** `batch/lanes-perf-0304-0232`
**Batch MR:** !204
**Status:** frozen

## Members (merge order)

| # | MR | Task | Branch | Approved | MR pipeline |
|---|----|------|--------|----------|-------------|
| 1 | !197 | TASK-0304 | `feature/TASK-0304-lane-covers-backend` | yes («Давай добивать остатки», блок «TASK-0304 + concurrency-оракул») | 808 success |
| 2 | !198 | TASK-0232 | `feature/SPEC-0035-TASK-0232-concurrency-oracle` | yes (тот же выбор) | 809 success |

## Why this batch

- both are CI/test-side changes (no runtime path), both edit `parallel/lanes.yaml`;
- two MRs, well under the 2–5 / 48 h limits;
- no hotfix, security incident or rollback in the set.

## Risks

- `must_own: [backend/**]` turns a previously silent gap into an ERROR. It is
  verified on the batch: `lane.py check --lane perf --files
  backend/app/delivery/service.py` → `ERROR … owned by lane(s) ['platform',
  'race'], not 'perf'`, and the unowned case is covered by the lane tests.
- `backend/**` belongs to `platform` by folder, so backend work from other lanes
  must name its files; this is the documented trade-off (D1–D5 in the task).
- the concurrency profile stays **out of the gate**: enabling it is a separate
  owner decision after calibration (SPEC-0035 §3/§9).

## Extra commit inside the batch

`build(ci): let pip retry the index instead of the whole job` — `PIP_TIMEOUT=60`,
`PIP_RETRIES=10`, `PIP_DISABLE_PIP_VERSION_CHECK=1`. Four jobs in three
pipelines died on `ReadTimeoutError` to `files.pythonhosted.org` on 2026-12-04,
each needing a manual retry; the knobs ride along because this batch already
carries platform work and the MR has to spend a pipeline anyway.

## Verification on the batch branch

- `pytest tests/performance tests/quality_gate tests/race -q -o pythonpath=.` —
  **255 passed**;
- `pytest backend/tests -q` — **1780 passed**;
- `python scripts/lane.py check` — batch branch: no task id, warning only;
- `gen_contracts.py --check` — unaffected (no `backend/app` change).

## Rollback

- Before merge: drop member 2; members are independent commits.
- After merge: `git revert -m 1 <batch-merge-sha>`; the oracle is inert unless
  `--profile concurrency` is passed, so reverting it only loses the tests and
  docs.

## Freeze

- Freeze SHA: head of `batch/lanes-perf-0304-0232` at merge time
- The heavy `quality:gate` + `build` + `deploy:dev` run once on `develop`.
