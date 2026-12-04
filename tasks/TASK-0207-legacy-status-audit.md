# TASK-0207 — Сверочный аудит легаси-статусов (M11–M15)

**Spec:** — (консистентность docs/process)
**Design:** `## Design` ниже (docs-only)
**Status:** DONE 2026-11-12
**Level:** standard (только документация, production-код не меняется)
**Source:** план работ 2026-11-12; память
`project/backlog-truth-stale-statuses`; шесть задач M11–M15 заявляли
`pending`/`in_progress`/`Planning` после фактического ship'а
**Created:** 2026-11-12

## Goal

Привести статусы шести легаси-задач (TASK-0088/0093/0094/0095/0098/0099)
в соответствие с кодом. Правило: статус меняется только по evidence
(файл:строка, тест, прогон). Выполненные — закрыть, частичные — сузить
scope до реального остатка, неактуальные — закрыть с as-built, остатки —
отдельными задачами.

## Design (docs-only)

- **What:** перевести 3 задачи в DONE (0094/0095/0098), сузить scope 3
  задач (0088/0093/0099) до подтверждённых остатков, создать 2 задачи на
  остатки (TASK-0208 backend, TASK-0209 frontend), синхронизировать
  `docs/AUDIT_FOR_AGENTS.md` и `PROJECT_STATUS.md`.
- **Where:** `tasks/TASK-00{88,93,94,95,98,99}-*.md`,
  `tasks/TASK-0208-*`, `tasks/TASK-0209-*`,
  `docs/AUDIT_FOR_AGENTS.md`, `PROJECT_STATUS.md`.
- **How to verify:** у каждого изменённого статуса — evidence-строка
  (файл:строка или тест); таргетные прогоны зелёные; `git diff` не
  содержит production-кода, миграций и CI. Approval по AGENTS.md §4.1 не
  требуется: production-код не пишется.

## Method

1. Read-only Explore-аудит: AC каждой задачи сверялись с кодом
   (grep/glob), без доверия полю `Status`.
2. Ключевые «остатки» перепроверены вручную (см. Spot-checks).
3. «Shipped»-блоки подтверждены таргетными тестами.
4. Вердикты: SHIPPED / PARTIAL / NOT STARTED / OBSOLETE.

## Spot-checks (2026-11-12)

| Проверка | Команда/факт | Вывод |
|---|---|---|
| Dependency CRUD (0099 B7) | `grep -rn dependencies backend/app/api/v1/*.py` — только FastAPI `dependencies=`, роутов нет | отсутствует |
| REST context-pack (0098 7.7) | `grep -rn context-pack backend/app/api/` — пусто; есть MCP-ресурс `app/mcp/resources.py:11` | REST отсутствует |
| SavedViews (0088) | `grep -rln SavedViews frontend/src` — пусто; признан устаревшим в TASK-0108 | OBSOLETE |
| j/k-навигация (0088) | в `AppShell.tsx:31` только `Ctrl+J` (тема) | отсутствует |
| `response_model` (0093 2.7) | `task_workflow.py` 0/9, `gitread.py` 0/10, `quality.py` 1/25, `notifications.py` 0/5 | не закрыт |
| `ReviewVerdictCard.test.tsx` (0093 3.8) | файла нет | не закрыт |
| Graceful drain (0098 9.4) | `main.py:50-52` — `task.cancel()` без `await` | минимально |
| M15 в roadmap | `ROADMAP_UNIFIED.md:155` — `0.17.0 | M15 ✅ | 4/4 | DONE` | milestone закрыт |

## Verification runs

```text
$ python -m pytest backend/tests/test_delivery.py \
    test_clarification_service.py test_clarification_api.py \
    test_stale_reaper.py test_inbox_events.py \
    test_lifecycle_enforcement.py test_agent_detail.py \
    test_dependencies.py -q
86 passed, 2 warnings in 6.84s
```

Frontend (для 0094/0095): `npm run build` (tsc -b + vite build) и
`npm test` — результаты в Evidence ниже.

## Verdicts and actions

| Task | Было | Вердикт | Действие |
|---|---|---|---|
| TASK-0088 drill-down UX | pending | PARTIAL | сузить: deep links на сущности, URL-табы, j/k; SavedViews убрать (OBSOLETE) |
| TASK-0093 S15.3 cleanup | in_progress | PARTIAL | сузить: 2.7, 3.7, 3.8; 2.9 и 3.6 закрыть как shipped |
| TASK-0094 S16.1 perf/a11y | нет статуса | PARTIAL (~90%) | DONE с as-built; AC bundle budget не выполнен → TASK-0209 AC6; a11y-остатки → TASK-0209 |
| TASK-0095 S16.2 perf/UX | In Progress | PARTIAL (7/8) | DONE с as-built; 4.4 (диалоги) → TASK-0209 |
| TASK-0098 M15 umbrella | Planning | OBSOLETE как трекер | DONE как umbrella; 7.7/9.4 → TASK-0208 |
| TASK-0099 agent backend gaps | in_progress | PARTIAL (6/7) | сузить до B7 (dependency CRUD) |

## Acceptance Criteria

- **AC1.** У каждого изменённого статуса есть evidence-строка.
- **AC2.** Остатки, не входящие в закрытые задачи, заведены отдельно
  (TASK-0208, TASK-0209).
- **AC3.** `docs/AUDIT_FOR_AGENTS.md` не противоречит roadmap (M15).
- **AC4.** Диф — только документация: нет `backend/`, `frontend/src/`,
  `alembic/`, `.gitlab-ci.yml`.

## Evidence

- Explore-аудит: 6 задач, 54 tool calls, вердикты по каждой AC.
- Spot-checks — таблица выше.
- Backend: **86 passed** (8 файлов тестов).
- Frontend: build/test — заполнено в блоке «Frontend evidence».
- AC4: `git diff --stat` — только `tasks/`, `docs/`, `PROJECT_STATUS.md`.

## Frontend evidence

```text
$ npm run build   # tsc -b && vite build
✓ built in 1.61s
BUILD_RC=0
dist/assets/Dashboard-*.js  433.01 kB │ gzip: 113.32 kB
dist/assets/index-*.js      468.97 kB │ gzip: 145.52 kB

$ npm test        # vitest run
Test Files  59 passed (59)
Tests       493 passed (493)
TEST_RC=0
```

AC TASK-0094 «chunks < 300KB» не выполнен — зафиксировано как отклонение
и перенесено в TASK-0209 AC6.

## DoD

- [x] AC1–AC2 (evidence + новые задачи).
- [x] AC3 (AUDIT_FOR_AGENTS синхронизирован).
- [x] AC4 (только docs).
- [x] PROJECT_STATUS обновлён.
