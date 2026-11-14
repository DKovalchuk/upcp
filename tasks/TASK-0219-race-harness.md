# TASK-0219 — контур гонок: harness, оракул O1 и калибровка на T1

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (§2, D5/D6)
**Status:** in_progress — каркас и оракулы готовы, калибровка на стенде в работе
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
      *Негативная половина подтверждена: прогон на dev-стенде (`develop`,
      :38083) — T1 **clean 0/5**. Позитивная (pre-fix сборка) — открыта.*
- [x] **AC2** Exit-коды проверены: `env` при недоступном стенде → **2** и
      `findings.json` пишется; внешний хост → отказ allowlist'ом;
      схема `findings.json` соответствует DESIGN §2.2 (код-путь bug даст
      AC1-калибровка).
- [x] **AC3** Контракт-тесты №1–4 зелёные: `tests/race` — **14 passed**;
      №5 (`aggregates_the_race_suite`) остаётся красным до TASK-0223.

## As-built (2026-11-13)

- `tests/race/contract.py` — `Observation`, `Verdict`, `RunContext`.
  Пакет импортируется как `race.*`: имя `tests` в этом репозитории уже
  занято `backend/tests` (`pythonpath = ["backend"]`), поэтому `tests.race`
  резолвился в чужой пакет.
- `tests/race/oracles.py` — O1 (видимость после create), O4 (ровно один
  уникальный create, остальные 409), O5 (ровно один claim), реестр `ORACLES`.
- `tests/race/runner.py` — профили `smoke|nightly`, allowlist локальных
  хостов, повторы, классификация `bug/probabilistic bug/flake/env/clean`,
  `findings.json` + `repro.sh`, exit 0/1/2.
- `tests/race/hypotheses/delivery.yaml` — T1/T4/T6; T6 помечен
  `enabled: false` до TASK-0220 (claim требует agent-token, иначе оракул дал
  бы ложную находку на 401).
- `tests/race/scenarios/delivery_t1.py`, `delivery_t4.py` — HTTP-провокации
  за `asyncio.Barrier`, без импортов `app.*`.
- `pyproject.toml` — маркер `race`; `tests/race/results/` в `.gitignore`.
- **Первый живой прогон (2026-11-14, dev-стенд :38083)**: T1 — `clean 0/5`;
  T4 — **`probabilistic bug` 4/5**: 8 одновременных `POST /api/v1/projects`
  с одним slug дали **500 вместо 409** (3 из 8). Находка вынесена в
  **TASK-0227**; это и есть G1 спеки (метод ловит не только известный класс).
- **Login rate limit**: по одному входу на прогон (`rate_limit.py:28` —
  5/мин), иначе повторы топили пробу в `env`; закреплено
  `tests/race/test_contract.py`.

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
