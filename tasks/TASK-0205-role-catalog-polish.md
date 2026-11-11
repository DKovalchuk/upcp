# TASK-0205 — Полировка каталога ролей (по fan-out ревью)

**Spec:** `specs/SPEC-0033-agent-role-catalog.md`
**Design:** `design/DESIGN-0033-agent-role-catalog.md` (delta при старте)
**Status:** backlog
**Level:** standard
**Source:** fan-out ревью 2026-11-11 (8 агентов, 7/7 аспектов; TASK-0199)
**Created:** 2026-11-11

## Goal

Закрыть minor/nit-находки fan-out, не меняя поведение ролей: снизить
дублирование, ускорить контракт-тест, унифицировать сканеры секретов и
убрать оставшиеся копии версии.

## Items

| # | Находка | Действие |
|---|---------|----------|
| 1 | Два ad-hoc сканера секретов (`test_agent_role_catalog`, `test_public_export_contracts`) | Один модуль-сканер или общий gitleaks-конфиг |
| 2 | `git check-ignore` по процессу на файл (10 спавнов) | Один вызов `--stdin -z` + общий `_git()` helper |
| 3 | `app_info.info({"version": ...})` — четвёртая копия версии (`main.py:189`) | Один источник (`app.version`/`importlib.metadata`) + тест метрики |
| 4 | Блок из 6 общих полей скопирован в 8 ролях | Генерация из шаблона или решение «само-содержательные файлы» в DESIGN |
| 5 | `lsp` отнесён к `_PRIVILEGED_TOOLS` | Вынести в отдельную категорию/переименовать |
| 6 | Политики AGENTS.md пересказаны в ролях | Решить: ссылки на разделы vs пересказ; запинить выбор |
| 7 | Fan-out разделитель таблицы ищется по всему телу | Привязать к строке после заголовка; `чисто` — внутри блока |
| 8 | Репозиторные контракты живут в `backend/tests` | Решить: оставить (precedent) или `tests/contracts/` + CI |
| 9 | Канонические команды в ролях | Запинить `python -m pytest ...`, `ruff check backend`, `mypy backend/app` |
| 10 | `parents[2]` в version-тесте хрупок | Использовать общий `ROOT`/fixture |

## Non-goals

- Не менять роли поведения (tools/model/contract) без отдельного решения.
- Не переносить workflows и не менять process-gates.

## Acceptance Criteria

- **AC1.** Выбранные пункты закрыты с тестами; невыбранные — с решением в
  DESIGN/TASK и причиной.
- **AC2.** Контракт-тест остаётся зелёным; число проверок не уменьшилось.
- **AC3.** Diff не меняет поведение ролей (только тесты/доки/структура).

## Design gate

- Level: standard
- Design: `## Design` при старте
- Approved: — (ожидается)

## DoD

- [ ] AC1–AC3 с evidence.
- [ ] PROJECT_STATUS/CHANGELOG.
