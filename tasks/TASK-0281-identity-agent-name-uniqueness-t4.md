# TASK-0281 — T4 на уникальность имени агента: 409, не 500

**Spec:** `specs/SPEC-0040-identity-probes.md` (R6, AC6; reopen 2026-12-02)
**Design:** `design/DESIGN-0040-identity-probes.md` (D7)
**Status:** done (2026-12-04) — находка + фикс, проба clean 0/5
**Level:** feature (в рамках SPEC-0040)
**Branch:** `feature/SPEC-0036-race-contour-finish`
**Created:** 2026-12-02
**Source:** матрица покрытия (пробел T4 вне delivery); решение владельца

## Goal

Доказать и закрыть класс T4 в identity: N параллельных `POST /api/v1/agents` с
одним именем должны давать **один 201 и остальные 409**, а не 500 из
`IntegrityError`. Проба — на существующем O4; фикс (если находка подтвердится) —
`conflict_on_unique` вокруг `flush` в `create_agent`, как в TASK-0227/0290.

## Design (as-built)

- `tests/race/scenarios/identity_t4_agent_name.py` — N воркеров за барьером,
  одно и то же имя `race-dup-<seed>-<uuid>`, наблюдения по одному на воркера
  (контракт O4).
- Гипотеза `identity-t4-agent-name` в `hypotheses/identity.yaml`, `class: T4`,
  `oracle: O4`, `profile: smoke` (класс T4 уже в smoke → гейт мержей).
- Фикс (если подтвердится): `with conflict_on_unique(self._session, "agent name
  already exists"): self._session.flush()` в `create_agent`; pre-check не
  добавляем — уникальность и так держит индекс.
- Red-тест на фикс: `backend/tests/test_agent_name_conflict_race.py` —
  два параллельных создания одного имени в двух сессиях → `Conflict`.

## Acceptance criteria

- [x] **AC1** Проба на текущей сборке дала находку: `bug (4/5) — O4: 7
      server error(s) instead of a conflict ([500])` (8 воркеров, одно имя).
- [x] **AC2** Фикс в `create_agent` (`conflict_on_unique` вокруг `flush`)
      делает пробу `clean 0/5 — exactly one winner among 8`; регресс-тест
      `test_a_duplicate_agent_name_is_a_conflict_not_a_server_error` красный до
      фикса (IntegrityError вместо `Conflict`), зелёный после.
- [x] **AC3** Проба в smoke (класс T4) и зелёная на здоровой сборке — гейт
      мержей не краснеет.

## Evidence (2026-12-02, стенд `upcp-race` :38084)

| Момент | Результат |
|---|---|
| до фикса | `bug (4/5)` — 7×500 вместо 409 |
| после фикса (образ пересобран) | `clean (0/5)` — exactly one winner among 8 |
| `backend/tests/test_agent_create_commit.py` | 10 passed (1 новый) |
| полный backend | **1760 passed** |
| идентичность целиком | все три пробы clean |

Стенд погашен: контейнеры 0, `/tmp/upcp-race-*` 0, `.env.race` удалён.

## Design gate

- Level: feature (в рамках SPEC-0040, reopen)
- Design: `design/DESIGN-0040-identity-probes.md` (D7)
- Red evidence: проба на стенде до фикса
- Open questions: 0
- Approved: Dmitry 2026-12-02 — «Бери T4 на уникальность имени агента»

## Closure (2026-12-04)

Фикс и проба в develop (`130054a`, MR !183). Develop-пайплайн **775**
(`9d728db`): `identity-t4-agent-name: clean (0/5) — exactly one winner among 8`;
`quality:gate` `exit 0`, `race=0`. Backend после правки — **1760 passed**;
`tests/race`+`tests/quality_gate` — **180 passed**.
