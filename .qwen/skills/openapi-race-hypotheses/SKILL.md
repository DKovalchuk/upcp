---
name: openapi-race-hypotheses
description: Turn an OpenAPI document into race hypotheses for the UPCP race contour — which write endpoints to target, which provocation class fits, which oracle can judge it, and the YAML shape the runner loads. Use when starting a hunt, when the nightly profile found nothing, or when a new endpoint family appears.
---

# From contract to hypotheses

A hypothesis is a falsifiable sentence about concurrent behaviour plus the
oracle that would catch it. "Something may race here" is not a hypothesis.

## Inputs

- `GET /openapi.json` from the stand (never from `backend/app`).
- The hypothesis file format: `tests/race/hypotheses/<area>.yaml`
  (`id`, `class`, `area`, `method`, `endpoint`, `provocation`, `oracle`,
  `expected`, `scenario`, `repeats`, `profile`).
- Oracle registry: `tests/race/oracles.py` (`O1`…`O13`); class profiles:
  `tests/race/runner.py` `PROFILE_CLASSES`.

## Where races actually live

Rank the endpoints before writing anything:

1. **Create with a derived identity** — a slug generated from `name`, or a
   caller-supplied one. Two clients, one name → one unique index.
2. **Create a child right after its parent** — the FK must see the parent's
   commit, not its in-memory row (T1).
3. **Update through a pre-check** — `query → if free → write` is a TOCTOU by
   construction; the index decides, and the loser must be a 409 (T4).
4. **Claim / assign / take-next** — any "first one wins" endpoint (T6).
5. **Read after write** — the same client immediately reading what it just
   created (O1), and a sibling reading it (visibility).
6. **Delete while reading** — 404 vs 500 on a row that vanishes mid-request.

Skip pure reads, health, metrics, docs and anything idempotent by design: a
probe there produces `flake`, not knowledge.

## Class → provocation → oracle

| Class | Provocation | Oracle |
|---|---|---|
| T1 | create parent, immediately create child N times | O1, O5 |
| T2 | two writers, one row, overlapping fields | O2/O3 (lost update) |
| T3 | delete while a reader holds the row | O6 (404, never 500) |
| T4 | N creates/renames with one slug behind a barrier | O4 (one winner, rest 409) |
| T5 | read-your-write from the same token | O1 |
| T6 | N claims of one unit of work | O7 (one owner) |

## Output

Write ≥ 5 hypotheses per hunt, one YAML entry each, and say in one line why
the oracle fits. Then map each to a scenario name; a hypothesis without a
scenario is a note, not a probe.

```yaml
- id: delivery-t4-project-slug
  class: T4
  area: delivery
  method: POST
  endpoint: /api/v1/projects
  provocation: N clients post a project with the same slug behind a barrier
  oracle: O4
  expected: exactly one 201 and the rest 409 (never a 500)
  scenario: delivery_t4
  repeats: 5
  profile: nightly
```

## Rules

- One hypothesis, one question. Two oracles in one entry hide which one fired.
- `profile: nightly` unless the probe finishes in seconds and is stable —
  the gate runs the smoke class on every develop merge.
- Never describe implementation ("the service flushes before commit") — you
  do not read the product. Describe the request order and the expected codes.
- If the contract has no uniqueness or no "first wins" semantics, say so and
  drop the hypothesis instead of inventing one.
