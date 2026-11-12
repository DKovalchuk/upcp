# TASK-0200 — KB layer 1: контракты из кода, заметки библиотек, опыт задач

**Spec:** `specs/SPEC-0034-knowledge-base.md`
**Design:** `design/DESIGN-0034-knowledge-base.md`
**Status:** DONE 2026-11-12
**Level:** feature
**Created:** 2026-11-11

## Goal

Дать агентам четыре источника знаний без новой инфраструктуры: контракты
API/БД генерируются из кода и проверяются в CI, знания о библиотеках
версионированы локально, опыт задач остаётся append-only, а дрейф ловится
гейтом.

## Non-goals

- Не строить pgvector/BM25 (layer 2) и MCP-фасад — до триггеров.
- Не заменять agentic search по `docs/`, `specs/`, `tasks/`.
- Не менять продуктовый код, схему БД, API.

## Design (delta к DESIGN-0034 §2)

| Файл | Изменение |
|------|-----------|
| `scripts/gen_contracts.py` | OpenAPI JSON + endpoints/schema/migrations markdown; `--check` |
| `docs/contracts/{openapi.json,api-endpoints.md,db-schema.md,migrations.md}` | сгенерированные артефакты с `last_verified` |
| `scripts/kb_sync_docs.py` | сверка версий зависимостей с `docs/kb/library-notes.md`, `--check` |
| `docs/kb/library-notes.md`, `docs/kb/README.md` | версионные заметки и карта ретрива/триггеры |
| `docs/architecture/api-design.md`, `data-model.md` | ссылки на контракты, исправление `/openapi.json` |
| `.gitlab-ci.yml` | job `docs:contracts` (lint stage), `docs/INDEX.md` |

## Acceptance Criteria

- **AC1.** `gen_contracts.py` строит контракты из `app.main` (102 пути,
  38 таблиц) и не теряет таблицы, которых нет в `alembic env.py`.
- **AC2.** `--check` красный до генерации (missing) и зелёный после;
  CI job `docs:contracts` падает при расхождении.
- **AC3.** `kb_sync_docs.py --check` зелёный на текущих версиях и красный
  при bump зависимости без обновления заметки.
- **AC4.** Layer 2 не начат: pgvector-миграций нет, триггеры описаны в
  `docs/kb/README.md` и DESIGN-0034.
- **AC5.** В сгенерированных артефактах и заметках нет секретов.

## Verification

| # | Проверка | Метод |
|---|----------|-------|
| V1 | Генерация | `python scripts/gen_contracts.py --check` (red → green) |
| V2 | Таблицы | grep по `db-schema.md`: 38 таблиц, включая notifications/agents/comments |
| V3 | Свежесть заметок | `python scripts/kb_sync_docs.py --check`; bump-тест вручную |
| V4 | CI | GitLab CI Lint + job в MR-пайплайне |
| V5 | Секреты | gitleaks на main; ревью артефактов |

Red: `--check` до генерации — `missing: docs/contracts/*`.

## Refactor check

| Триггер | Решение |
|---------|---------|
| `api-design.md` дублирует инвентарь | заменить ссылкой на `api-endpoints.md` |
| `data-model.md` устарел | баннер-ссылка на `db-schema.md`, нарратив сохранить |

## Design gate

- Level: feature
- Design: `design/DESIGN-0034-knowledge-base.md`
- Red evidence: `gen_contracts.py --check` (missing)
- Open questions: 0
- Approved: Dmitry 2026-11-11 — "Подтверждаю. Поехали!" (DESIGN-0034)

## DoD

- [x] AC1–AC5 с evidence.
- [x] Design approved до кода.
- [x] PROJECT_STATUS/CHANGELOG.

## Evidence

- **AC1** — `gen_contracts.py` из `app.main`: `openapi.json` **102 пути**,
  `api-endpoints.md` **138 строк** метод/путь (102 уникальных путей),
  `db-schema.md` **38 таблиц** (против 9 в `alembic/env.py`),
  `migrations.md` head **0024**, 25 ревизий; `--check` локально green.
- **AC2 (drift)** — red до генерации: `missing: docs/contracts/*` ×4;
  green после. CI: пайплайн **#638**, job `docs:contracts` **success**
  (`contracts: OK (4 file(s))`).
  Найдены и исправлены два дефекта гейта в CI:
  1. `GIT_DEPTH: 1` — `git log` не видел историю → `last_verified` расходился;
  2. `CI_COMMIT_SHA` имел приоритет над `git log` — SHA запускаемого коммита
     не равен SHA последнего коммита по backend; git log теперь первичен.
- **AC3 (свежесть)** — red до заметок (`missing: docs/kb/library-notes.md`);
  bump `fastapi>=0.115→>=0.116` без правки → `stale note: fastapi …`
  rc=1; после восстановления — `library notes: OK (8 pinned)` (CI #638).
- **AC4 (layer 2 не начат)** — pgvector/embedding-миграций нет
  (`ls versions | grep -i vector` — пусто); триггеры зафиксированы в
  `docs/kb/README.md` и DESIGN-0034.
- **AC5 (секреты)** — `grep` по `docs/contracts` и `docs/kb` на
  `ghp_/sk-/glpat-/BEGIN RSA` — совпадений нет; gitleaks идёт на экспорте
  `main`.
- **Delivery** — MR **!142** (6 атомарных коммитов).

## Multi-factor analysis (2026-11-12)

| Аспект | Результат |
|--------|-----------|
| Требования | AC1–AC5 покрыты; D1–D8 соблюдены; гейт жёсткий с первого мержа |
| Архитектура | генерация один раз → коммит → проверка в CI; контракты отдельны от runtime |
| Производительность | `docs:contracts` — секунды (полная клонка 11 МБ, pip cache) |
| Безопасность | артефакты без секретов; git-вызовы через `safe.directory`; сеть не используется |
| Надёжность/наблюдаемость | два CI-дефекта пойманы до мержа; логи гейта называют файлы и команду восстановления |
| Тесты | red: missing/stale; green: contracts OK, notes OK; ручной bump-сценарий |
| Документация | `docs/kb/README.md`, INDEX, api-design (исправлены пути), data-model (баннер) |
| Долг | golden-набор и eval — TASK-0201; счётчики использования KB отсутствуют |
