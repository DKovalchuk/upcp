# TASK-0221 — роль race-hunter и skills чёрного ящика

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (D1, §2.1)
**Status:** ready
**Level:** standard
**Branch:** `feature/TASK-0221-race-hunter-role`
**Created:** 2026-11-13

## Goal

В каталоге ролей появляется `race-hunter`: генерирует гипотезы и сценарии
по OpenAPI и стенду, **не имея доступа** к `backend/app`, `alembic/`,
`frontend/src`; запись — только в `tests/race/`. Контракт каталога
проверяет это машинно.

## Non-goals

- Роль не правит продукт, не мержит, не создаёт задачи со статусом выше
  `backlog` (черновик TASK пишет, утверждает владелец).
- Не заменяет `cybersecurity-engineer` (D1).

## Scope

- `.qwen/agents/race-hunter.md` — frontmatter по образцу
  `cybersecurity-engineer` (`approvalMode: plan`), но с write-scope:
  `write_file`/`edit` разрешены только для `tests/race/**` (в контракте роли
  и в контракт-тесте).
- `.qwen/skills/openapi-race-hypotheses/SKILL.md`,
  `.qwen/skills/concurrency-scenario-generator/SKILL.md`,
  `.qwen/skills/flake-triage/SKILL.md` — версионируются исключением в
  `.gitignore` (как `.qwen/agents/`), решение D9.
- `backend/tests/test_agent_role_catalog.py` — 10 ролей, запрет write вне
  `tests/race/`, отсутствие `backend/app` в разрешённых путях.

## Acceptance criteria

- [ ] **AC1** Контракт-тест каталога зелёный: 10 ролей, `race-hunter`
      read-only по продукту и write только в `tests/race/`.
- [ ] **AC2** Негативный кейс: роль с `write_file` в `backend/app` валит тест.
- [ ] **AC3** Три skills существуют, версионируются и описаны в
      `docs/13-model-routing.md` (intent: Pro для гипотез, routine для прогонов).
- [ ] **AC4** Пробный запуск роли: на `openapi.json` выдаёт ≥ 5 гипотез в
      формате YAML и ни одного импорта `app.*` в предложенных сценариях.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_agent_role_catalog.py::test_all_ten_roles_exist` | contract | AC1 |
| T2 | `test_race_hunter_write_scope_is_tests_race` | contract | AC1/AC2 |
| T3 | `test_race_hunter_cannot_read_backend_app` | contract | AC1 |
| T4 | пробный запуск роли | manual | AC4 |

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md` (D1, D9)
- Red evidence: контракт-тесты пишутся первыми (роли нет → красные)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»
