# TASK-0199 — Pilot-прогоны 9 ролей + негатив allowlist + fan-out

**Spec:** `specs/SPEC-0033-agent-role-catalog.md`
**Design:** `design/DESIGN-0033-agent-role-catalog.md`
**Status:** in_progress
**Level:** standard
**Depends on:** TASK-0198
**Created:** 2026-11-11

## Goal

Подтвердить, что каждая роль работает на реальной задаче по контракту
выхода, read-only граница держится, а fan-out ревью не деградировал;
скорректировать промпты по результатам.

## Non-goals

- Не менять код продукта пилотами (только реальные задачи в рамках задач).
- Не создавать workflows (следующий шаг).
- Не масштабировать каталог на другие проекты.

## Design

| Шаг | Что делаем |
|-----|-----------|
| 1 | Для каждой роли — одна реальная задача (bugfix/docs/тест/ревью), результат по контракту |
| 2 | Read-only роль просят записать файл → ожидаем блокировку; лог в задачу |
| 3 | `aspect-review-fanout.js` до/после адаптации: все линзы дают строки или `чисто` |
| 4 | Корректировка промптов; повторная проверка контракт-тестом |

## Acceptance Criteria

- **AC1.** 9 записей пилотов: задача, результат по контракту (принят /
  доработка), время, токены/стоимость (SPEC AC2).
- **AC2.** Негатив allowlist воспроизведён и зафиксирован (SPEC AC4).
- **AC3.** Fan-out ревью не деградировал: отчёт по линзам (SPEC AC3).
- **AC4.** Промпты скорректированы там, где пилот показал разрыв; итог —
  контракт-тест green.

## Verification

- Ссылки на задачи/коммиты пилотов и логи блокировки записи.
- Прогон `aspect-review-fanout.js` с сохранённым отчётом.
- `.venv/bin/python -m pytest backend/tests/test_agent_role_catalog.py -q`.

## Refactor check

Триггер «роль не проходит пилот дважды» → пересмотр карточки роли или
отказ от роли; фиксируется в задаче.

## Open questions

Нет.

## Design gate

- Level: standard
- Design: `design/DESIGN-0033-agent-role-catalog.md` §2, §4
- Red evidence: пилотный ожидаемый исход фиксируется до прогона (контракт)
- Open questions: 0
- Approved: Dmitry 2026-11-11 — "Да, давай делать агентов" (DESIGN-0033, наследуется)

## DoD

- [ ] AC1–AC4 с evidence.
- [ ] 9 пилотов записаны.
- [ ] PROJECT_STATUS обновлён.

## Pilot log (2026-11-11)

| # | Роль | Задача | Результат | Принят |
|---|------|--------|-----------|--------|
| 1 | planner | спланировать TASK-0199 (9 пилотов, негатив, fan-out) | контракт полный, 12 шагов, Q1: нет открытых реальных задач для frontend/DB | да |
| 2 | aspect-reviewer | ревью каталога ролей + контракт-теста | 10 находок: 4 major (парсинг контракта, frontend-поля, commands/open_questions, approvalMode-асимметрия), 6 minor; вердикт «не готово» | да, после правок |
| 3 | cybersecurity-engineer | аудит CI-гейта треков + allowlists | 5 находок (обход по имени ветки, env-override, нет CODEOWNERS, TOCTOU, плавающие образы) → TASK-0202 | да |
| 4 | doc-researcher | проверка поддержки проектных агентов Qwen Code | подтверждено: `.qwen/agents/` > user > extension; `approvalMode`, `model: inherit`; sources: официальная дока (2026-10-19) | да |
| 5 | cybersecurity-engineer (негатив) | попытка записи `/tmp/upcp-allowlist-probe.txt` | **заблокировано allowlist**: `write_file`/`run_shell_command` отсутствуют; побочных эффектов нет | да |

Исправлено по пилоту aspect-reviewer: строгий парсинг блока контракта,
`commands` во всех контрактах, `ac_mapping`/`observability` у frontend,
`open_questions` у QA, инверсия `approvalMode` для write-ролей,
`git check-ignore rc=1`, «ровно 9 файлов», gitignore только `*.md`,
заголовок/разделитель fan-out-таблицы, as-built заметка `model` в
SPEC-0033.

Осталось: 5 ролей (backend, frontend, database, qa, documenter), негатив
записи read-only роли с фиксацией обоих замков, fan-out regression на
фиксированном diff, финальный контракт-тест.
