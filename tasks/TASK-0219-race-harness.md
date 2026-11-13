# TASK-0219 — контур гонок: harness, оракул O1 и калибровка на T1

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (§2, D5/D6)
**Status:** ready
**Level:** standard
**Branch:** `feature/TASK-0219-race-harness`
**Created:** 2026-11-13

## Goal

Появляется исполняемый скелет контура и **доказательство чувствительности**:
проба T1 обязана найти известный дефект commit-до-ответа на сборке без фикса
и не найти его на `develop`.

## Non-goals

- Никаких правок `backend/app`, CI и `quality:gate` — это TASK-0222/0223.
- Никаких гипотез кроме T1.

## Scope

- `tests/race/runner.py` — профили `smoke|nightly`, `--area`, `--report`,
  exit 0/1/2, `findings.json` по контракту DESIGN §2.2.
- `tests/race/oracles.py` — реестр `ORACLES`, оракул **O1** (2xx-create виден
  следующему запросу другого соединения).
- `tests/race/hypotheses/delivery.yaml` — гипотеза `T1` для `POST /projects`.
- `tests/race/scenarios/test_delivery_t1.py` — chain create → dependent create.
- `pyproject.toml` — маркер `race`.

## Acceptance criteria

- [ ] **AC1** Прогон против сборки без фикса (`c1e7cdc^`, worktree + compose)
      даёт находку T1 с `repro.sh`; прогон против `develop` — 0 находок.
- [ ] **AC2** Exit-коды: 0 — чисто, 1 — подтверждённый баг, 2 — стенд/окружение;
      `findings.json` соответствует схеме DESIGN §2.2.
- [ ] **AC3** Контракт-тесты `tests/race/test_contour_contract.py` №1–4 зелёные
      (№5 остаётся красным до TASK-0223).

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_contour_contract.py::test_runner_exposes_smoke_and_nightly_profiles` | contract | AC3 |
| T2 | `test_oracle_registry_covers_visibility_uniqueness_and_claim` | unit | AC3 |
| T3 | `test_oracle_o1_flags_a_stale_read` | unit | AC1 |
| T4 | калибровочный прогон pre-fix / develop | integration | AC1 |

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: `tests/race/test_contour_contract.py` — 5 failed (2026-11-13)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»
