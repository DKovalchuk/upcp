# TASK-0198 — Каталог 9 ролей: файлы `.qwen/agents` + контракт-тест

**Spec:** `specs/SPEC-0033-agent-role-catalog.md`
**Design:** `design/DESIGN-0033-agent-role-catalog.md`
**Status:** in_progress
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

- [ ] AC1–AC4 с evidence.
- [ ] Design approved до создания ролей.
- [ ] Пилоты — TASK-0199.
- [ ] PROJECT_STATUS и CHANGELOG.
