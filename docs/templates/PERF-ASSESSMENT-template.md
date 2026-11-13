# Perf assessment template (SPEC-0035 / TASK-0217)

> Bounded narrative format for the `perf-review` agent. Numbers must be copied
> from `pipeline-<id>.json`; hypotheses are marked as hypotheses. Keep the
> whole assessment ≤ 120 lines.

### Perf assessment — <verdict profile> · pipeline #<id>

**Verdict:** `<improved|neutral|regressed|insufficient_data>` · **Commit:** `<sha12>` · **Merged MRs:** <!iid …>

#### What changed

One paragraph: the verdict, the reference kind (rolling median / baseline /
none) and what the run did in plain language.

#### Key deltas

| Scenario | Metric | Reference | Current | Δ% | Status |
|----------|--------|-----------|---------|----|--------|
| … | … | … | … | … | … |

At most 10 rows: regressions first, then improvements, then the largest
unchanged movements.

#### Context

- Merged MRs and their titles.
- Diffstat: N files, M commits; list the 3 most relevant paths if the pack
  names them.
- Nightly load runs: state whether this is a `load` profile verdict.

#### Reading

- What the numbers mean for the product (latency visible to users, throughput
  headroom, error budget).
- Explicitly separate **observed** facts from **hypotheses** about causes.
- If the verdict is `insufficient_data`, say which reference is missing and
  what will establish it.

#### Recommendation

One to three concrete actions, or "none — keep monitoring" with the metric to
watch. No generic advice.

#### Links

- Pipeline: `<pipeline_url>`
- Verdict artifact: `perf-verdict.json` (job `perf:verdict`)
- Baseline/budgets: `docs/testing/performance-baselines.md`
