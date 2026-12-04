---
name: concurrency-scenario-generator
description: Write a UPCP race scenario that actually races — asyncio.Barrier instead of sleeps, deterministic unique ids, observations instead of assertions, one sign-in per run, the localhost guard, and the matching hypothesis entry. Use when turning a hypothesis into tests/race/scenarios/<name>.py.
---

# Writing the scenario

A scenario returns `Observation`s; the oracle judges them. If your scenario
decides pass/fail, the contour is broken.

## Skeleton

```python
from race.contract import Observation, RunContext

async def run(client, ctx: RunContext) -> list[Observation]:
    headers = ctx.auth_headers()          # one sign-in per run, shared
    path = "/api/v1/projects"
    barrier = asyncio.Barrier(ctx.workers)

    async def attempt(index: int) -> Observation:
        await barrier.wait()              # all N leave together
        response = await client.post(path, json={...}, headers=headers)
        return Observation("POST", path, response.status_code, connection=f"c{index}")

    return list(await asyncio.gather(*(attempt(i) for i in range(ctx.workers))))
```

## Rules that keep a run honest

- **Barrier, never `sleep`.** A sleep is a guess about scheduling; the barrier
  is the provocation. If the request sequence matters, order it explicitly.
- **Unique data per repeat.** Embed `ctx.seed` + `uuid4().hex[:8]` in every
  name/slug, otherwise repeat 2 hits repeat 1's leftovers.
- **Seed parents through the API**, not the DB: the scenario must work
  against a black box. A failed seed returns one `Observation` so the oracle
  reports `env`, never a fake `bug`.
- **Record the path template, not the concrete URL** — `endpoint` in
  findings must group (`/api/v1/projects/{id}`, not the uuid).
- **No assertions in the scenario.** Codes, counts, bodies → `Observation`.
- **One resource family per scenario.** Mixing endpoints makes a red run
  unattributable.
- **Writes stay inside `tests/race/`**: scenario file, hypothesis entry, and
  nothing else.

## After it runs

1. `python tests/race/runner.py --profile smoke --only <hypothesis-id> --report`
2. Read `tests/race/results/<run_id>/findings.json` — the verdict comes from
   the oracle, the numbers from `reproducibility` (`0/5` … `5/5`).
3. Prove the probe can fail: break the behaviour on purpose (swap the
   handler in the container) and confirm the same probe goes red. A probe
   that has never been red is not evidence.

## Checklist

- [ ] barrier present, sleeps absent
- [ ] ids unique per repeat
- [ ] parent seeding via API with `env` fallback
- [ ] path templates in observations
- [ ] hypothesis entry added (`tests/race/hypotheses/<area>.yaml`)
- [ ] ran green on a clean build and red on a deliberately broken one
