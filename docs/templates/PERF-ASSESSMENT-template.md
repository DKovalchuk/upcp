# Perf assessment template (SPEC-0035 / TASK-0226)

> Skeleton, not a cage. The assessment is **free form**: prose is fine, humour
> is welcome. Two hard rules: the first line keeps the heading below (the
> publisher validates it), and every number is copied from
> `pipeline-<id>.json`. Keep the whole text ≤ 120 lines — it is read as a
> GitLab note.

### Perf assessment — <verdict profile> · pipeline #<id>

**Verdict:** `<improved|neutral|regressed|insufficient_data>` · **Commit:** `<sha12>` · **Merged MRs:** <!iid …>

#### What changed

Plain language: the verdict, the reference kind (rolling median / baseline /
none), and what the run did. One paragraph is enough.

#### Key deltas

Regressions first, then improvements, then the largest unchanged movements.
A short table is welcome, but a sentence like "p95 на /projects вырос на 60 %"
is just as valid.

| Scenario | Metric | Reference | Current | Δ% | Status |
|----------|--------|-----------|---------|----|--------|
| … | … | … | … | … | … |

At most 10 rows.

#### Context

- Merged MRs and their titles.
- Diffstat: N files, M commits; the 3 most relevant paths if the pack names them.
- Nightly load runs: state whether this is a `load` profile verdict.

#### Reading

- What the numbers mean for the product (latency users see, throughput
  headroom, error budget).
- Separate **observed** facts from **hypotheses** about causes.
- If the verdict is `insufficient_data`, say which reference is missing and
  what will establish it.

#### Recommendation

One to three concrete actions, or "none — keep monitoring" with the metric to
watch. No generic advice.

#### Links

- Pipeline: `<pipeline_url>`
- Verdict artifact: `perf-verdict.json` (job `perf:verdict`)
- Baseline/budgets: `docs/testing/performance-baselines.md`

---

Anything beyond these sections is allowed. A closing line a human would
actually read ("p95 как погода в ноябре: холодно, но терпимо") beats another
table.
