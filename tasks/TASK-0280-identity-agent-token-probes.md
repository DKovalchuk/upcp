# TASK-0280 — Пробы identity: агент → токен → использование (T1/O1)

**Spec:** `specs/SPEC-0040-identity-probes.md` (R1–R5, AC1–AC5)
**Design:** `design/DESIGN-0040-identity-probes.md` (D1–D6)
**Status:** done (2026-12-04) — обе пробы в smoke, clean 0/5
**Level:** feature (в рамках SPEC-0040)
**Branch:** `feature/SPEC-0036-race-contour-finish`
**Created:** 2026-12-02
**Source:** матрица покрытия `docs/ops/race-taxonomy.md` (пробел identity); gate 3296

## Goal

Закрыть область `identity` двумя пробами класса T1: (1) создание агента →
выдача токена; (2) выдача токена → немедленное использование. Обе — на
существующем оракуле O1, в smoke гейта (класс T1), с регресс-защитой двух
исторических дефектов (3296 — 404 на `/tokens`; 0143 — токен не виден auth).

## Design (as-built)

- `tests/race/scenarios/identity_t1_agent_then_token.py` — одна цепочка на
  попытку: `POST /api/v1/agents` → `POST /api/v1/agents/{id}/tokens`;
  возвращает ровно два наблюдения (контракт O1).
- `tests/race/scenarios/identity_t1_token_then_use.py` — setup агента не
  наблюдается; наблюдения: выдача токена (JWT) → `GET /api/v1/agent/me` с
  `X-Agent-Token` (scope `agent:self`).
- `tests/race/hypotheses/identity.yaml` — две гипотезы, `class: T1`,
  `oracle: O1`, `profile: smoke`; имена с префиксом `race-id-`.
- Raw-токен не логируется и не попадает в `findings.json`.

## Acceptance criteria

- [x] **AC1** `identity-t1-agent-then-token` clean на здоровой сборке
      (проверено). Красный на мутанте — **не воспроизведён** (см. ниже).
- [x] **AC2** `identity-t1-token-then-use` clean на здоровой сборке; мутант
      тоже чист (см. ниже).
- [x] **AC3** Не-2xx создание → `env` (O1 покрыт unit-тестом).
- [x] **AC4** Уникальные имена: прогоны подряд без 409 (наблюдалось).
- [x] **AC5** Находка идёт общим каналом — код канала не менялся.

## Calibration outcome (честно)

Живой прогон 2026-12-02 на стенде `upcp-race`:

| Сборка | `agent-then-token` | `token-then-use` |
|---|---|---|
| честная | `clean 0/5` | `clean 0/5` |
| мутант без `db.commit()` (8 воркеров) | `clean 0/5` | `clean 0/5` |
| мутант без `db.commit()` (50 воркеров) | `clean 0/5` | — |

Причина: однопроцессный uvicorn (`--host --port`, без `--workers`). Teardown
коммитит сразу после отправки ответа и раньше следующего запроса клиента,
поэтому окно «ответ → commit» поведенчески не открывается. Исторический
gate 3296 проявился в другой конфигурации (нагрузка/процессы).

**Следствие:** пробы не доказывают класс; они — регресс-защита ручек
(404/401/500, scope/auth). Первичная защита класса — статический аудит
TASK-0211. Записано в SPEC-0040 AC1/AC2 и DESIGN-0040 §4.2.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| 1 | `test_contour_contract.py::test_identity_probes_are_wired` | unit | AC1, AC2 |
| 2 | `test_contour_contract.py::test_every_hypothesis_names_a_registered_oracle_and_an_existing_scenario` | unit | AC1, AC2 |
| 3 | живой прогон honest (обе пробы clean) | manual pilot | AC1, AC2, AC4 |
| 4 | мутант без `commit` в `create_agent` / `create_agent_token` | manual pilot | AC1, AC2 |

## Design gate

- Level: feature
- Design: `design/DESIGN-0040-identity-probes.md`
- Red evidence: контракт-тест падал до появления YAML и сценариев
- Open questions: 0
- Approved: Dmitry 2026-12-02 — «Начинай identity-пробу agent → token»
- D2 revised 2026-12-02 по замеру (одна цепочка не чувствительна): N цепочек
  за барьером, O1 судит представительную пару — это реализация внутри той же
  цели/AC, гейт не переоткрывался

## Closure (2026-12-04)

Слито в develop (`130054a`, MR !183). Подтверждено develop-пайплайном **775**
(`9d728db`): `identity-t1-agent-then-token` и `identity-t1-token-then-use` —
`clean (0/5)`; `quality:gate` `exit 0`, `race=0`. Локально
`tests/quality_gate tests/race` — **180 passed**.
