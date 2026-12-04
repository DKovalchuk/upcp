# TASK-0198 — Каталог 9 ролей: файлы `.qwen/agents` + контракт-тест

**Spec:** `specs/SPEC-0033-agent-role-catalog.md`
**Design:** `design/DESIGN-0033-agent-role-catalog.md`
**Status:** DONE 2026-11-11
**Level:** feature
**Created:** 2026-11-11

## Goal

Девять ролей как код в проекте: frontmatter + контракт выхода, минимальный
tools allowlist, read-only роли без записи; целостность каталога защищена
контракт-тестом.

## Non-goals

- Не создавать workflow и не менять `.qwen/settings.json` (D1).
- Не копировать 22 роли disabled-расширения.
- Не пилотировать роли — TASK-0199.

## Design (delta к DESIGN-0033 §2)

| Файл | Изменение |
|------|-----------|
| `.qwen/agents/planner.md` … `documenter.md` (9) | миссия → границы → процесс → контракт выхода; ≤ 120 строк |
| `backend/tests/test_agent_role_catalog.py` | 9 файлов, frontmatter, name↔file, allowlist, контракт, read-only без write |
| `.qwen/agents/aspect-reviewer.md` | адаптация существующей роли; имя и row-контракт сохранены (D4) |
| `.gitignore` | `.qwen/*` + `!.qwen/agents/`: каталог ролей версионируется, `settings.json` остаётся ignored |

## Acceptance Criteria

- **AC1.** 9 файлов валидны: frontmatter (name/description/tools, без
  `model`), имя совпадает с файлом, у read-only ролей нет write-инструментов
  (SPEC AC1, DESIGN D1/D2).
- **AC2.** У каждой роли есть секция контракта выхода с обязательными
  полями (DESIGN §2.2).
- **AC3.** `aspect-reviewer` сохраняет совместимость с
  `aspect-review-fanout.js`: имя, row-таблица или `чисто` (SPEC AC3).
- **AC4.** Контракт-тест red до создания файлов, green после; diff — только
  роли и тест.

## Verification

| # | Проверка | Метод |
|---|----------|-------|
| V1 | Контракт-тест | `.venv/bin/python -m pytest backend/tests/test_agent_role_catalog.py -q` |
| V2 | Лимит размера | `wc -l .qwen/agents/*.md` ≤ 120 |
| V3 | Read-only негатив статикой | тест: `edit`/`write_file` отсутствуют у 4 read-only ролей |

Red: контракт-тест пишется первым — падает на отсутствии 9 файлов.

## Refactor check

| Триггер | Решение |
|---------|---------|
| Роль > 120 строк | разделить миссию или вынести процедуру в текст лидера |
| Дублирование промптов | без include (D5) |

## Open questions

Нет.

## Design gate

- Level: feature
- Design: `design/DESIGN-0033-agent-role-catalog.md`
- Red evidence: контракт-тест (падает до файлов)
- Open questions: 0
- Approved: Dmitry 2026-11-11 — "Да, давай делать агентов" (DESIGN-0033)

## DoD

- [x] AC1–AC4 с evidence.
- [x] Design approved до создания ролей.
- [x] Пилоты — TASK-0199 (отдельная задача).
- [x] PROJECT_STATUS и CHANGELOG (evidence-MR).

## Evidence

- **AC1** — 9 файлов в `.qwen/agents/`; контракт-тест
  `backend/tests/test_agent_role_catalog.py` **10 passed**; red на чистом
  HEAD — **2 failed** (нет файлов и frontmatter). Live-проверка загрузки:
  делегирование в `planner` вернуло ровно поля контракта
  (`scope/files/current_state/plan/decisions/ac_test_matrix/evidence/risks/open_questions`,
  `evidence=role-loaded`).
- **AC2** — у каждой роли секция `## Контракт выхода` (у
  `aspect-reviewer` — `## Формат ответа`), общие поля
  `scope/files/evidence/risks` присутствуют; тест
  `test_output_contract_sections`.
- **AC3** — `aspect-reviewer` сохранил имя, `approvalMode: plan`,
  маркеры `Аспект / Серьёзность / Файл:строка / чисто`; тест
  `test_aspect_reviewer_fanout_compatibility`.
- **AC4** — diff: 9 ролей, контракт-тест, `.gitignore`, файл задачи; роли
  **52–63 строки** (лимит 120); read-only роли без `edit/write_file` и с
  `approvalMode: plan` (тест `test_read_only_roles_are_locked_twice`).
- **Gitignore** — `.qwen/*` + `!.qwen/agents/`: `git check-ignore` не
  игнорирует роли и по-прежнему игнорирует `.qwen/settings.json`
  (в нём локальный токен) — тесты `test_role_files_are_not_git_ignored`,
  `test_settings_are_still_ignored`.
- **MR** — !135.

## Multi-factor analysis (2026-11-11)

| Аспект | Результат |
|--------|-----------|
| Требования | R1–R3, R6, R8 SPEC-0033 покрыты файлами и тестами |
| Архитектура | Роли — самодостаточные файлы; лидер — главная сессия; без include |
| Токен-экономия | 52–63 строки на роль, стабильный префикс, динамика в конце; читаются только нужные диапазоны; контракт обязывает краткий ответ |
| Безопасность | read-only = allowlist + plan mode; settings с токеном не версионируется |
| Надёжность | контракт-тест ловит дрейф фронтматтера/инструментов; live smoke планировщика |
| Тесты | 9 контрактных тестов; негатив read-only статикой; пилоты — TASK-0199 |
| Документация | файл задачи; PROJECT_STATUS/CHANGELOG — evidence-MR |
| Долг | пилоты девяти ролей ещё не проведены (TASK-0199) |
