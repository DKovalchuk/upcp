# TASK-0205 — Полировка каталога ролей (по fan-out ревью)

**Spec:** `specs/SPEC-0033-agent-role-catalog.md`
**Design:** `design/DESIGN-0033-agent-role-catalog.md` + `## Design` ниже
(approved 2026-11-12)
**Status:** DONE 2026-11-13 — member !148 → batch, batch MR !151 →
develop `e628788`, develop #659 all-green, dev `:3073` healthy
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

## Design (standard, 2026-11-12)

**Current state.**
`backend/tests/test_agent_role_catalog.py` (350 строк): 7 regex-паттернов
секретов + `_secret_hits`; `git check-ignore` вызывается на каждый файл
(~10 спавнов); fan-out-проверки ищут разделитель и `чисто` по всему телу;
`_ROOT = parents[2]`. `test_public_export_contracts.py` (90 строк) держит
свой `JWT_PATTERN`. `backend/app/main.py:189` пишет
`app_info.info({"version": "0.22.0"})` — четвёртая копия версии (уже
помечена в docstring `test_version_consistency`). Из ролей канонические
команды есть только в `backend-developer`.

**Target.**
1. `backend/tests/_secret_scan.py` — объединённые `SECRET_PATTERNS`
   (включая JWT), `scan_text()` и само-тест выборки; оба теста импортируют
   модуль.
2. `backend/tests/_paths.py` — `ROOT`; используют version/catalog/CI-тесты.
3. `check_ignore_many(paths)` — один `git check-ignore --stdin -z`.
4. `app_info.info({"version": app.version})`; поведенческий тест читает
   `generate_latest()` и сверяет label с версией из `pyproject.toml`.
5. Fan-out-разделитель и `чисто` проверяются внутри блока от строки
   заголовка до следующего `##`.
6. `qa-engineer.md` получает строку канонических проверок; тест пинит
   `python -m pytest …`, `ruff check backend`, `mypy backend/app` в
   `backend-developer` и `qa-engineer`.

**Решения по невыбранным пунктам.**
- **D1.** Общий Python-модуль сканера, не gitleaks-конфиг: тесты остаются
  герметичными, без новой зависимости.
- **D2 (item 4).** Роли остаются само-содержательными; 6 общих полей не
  шаблонизируются — переносимость роли важнее DRY.
- **D3 (item 5).** `lsp` остаётся в `_PRIVILEGED_TOOLS` (консервативно: он
  поднимает сервер); добавляется комментарий, поведение не меняется.
- **D4 (item 6).** Политики AGENTS.md в ролях пересказываются осознанно:
  роль должна работать вне UPCP; ядро контракта пинится тестами.
- **D5 (item 8).** Репозиторные контракты остаются в `backend/tests`
  (precedent); перенос в `tests/contracts/` — отдельная задача с CI-обвязкой.
- **D6 (item 3).** `app.version` — единственный runtime-источник; литерал
  остаётся только в конструкторе FastAPI и защищён version-тестом.

**AC ↔ tests.**

| AC | Проверка |
|----|----------|
| AC1 | `_secret_scan` self-test + оба контракт-теста; `check_ignore_many`; metric-label test; fan-out block test; canonical-commands test |
| AC2 | `pytest --collect-only` — число проверок каталога не меньше 16; все зелёные |
| AC3 | diff: `backend/tests/*`, `backend/app/main.py` (значение метрики не меняется), `.qwen/agents/qa-engineer.md` (одна строка), доки |

**Red evidence:** новый `test_app_info_metric_has_one_version_source`
(сейчас падает на литерале), `test_fanout_checks_are_scoped_to_block`
(хелпера нет), `test_qa_role_lists_canonical_commands` (команд нет),
`test_scanner_module_is_shared` (модуля нет).

## Acceptance Criteria

- **AC1.** Выбранные пункты закрыты с тестами; невыбранные — с решением в
  DESIGN/TASK и причиной.
- **AC2.** Контракт-тест остаётся зелёным; число проверок не уменьшилось.
- **AC3.** Diff не меняет поведение ролей (только тесты/доки/структура).

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: 7 failed до реализации (см. Evidence)
- Open questions: 0 (items 4/5/6/8 закрыты решениями D2–D5)
- Approved: Dmitry 2026-11-12 — "Утверждаю TASK-0205 и TASK-0192."

## Evidence (2026-11-12)

**Red — 7 failed / 25 passed:**

```text
FAILED test_secret_scanner_is_shared_by_both_contract_tests
FAILED test_check_ignore_uses_one_batched_call
FAILED test_fanout_block_helper_is_scoped_to_the_header_block
FAILED test_qa_engineer_pins_canonical_commands
FAILED test_contract_tests_share_one_paths_module
FAILED test_app_info_metric_reads_the_single_version_source
FAILED test_app_info_metric_label_matches_pyproject
```

**Найдено в зелёной фазе (исправлено, ассерты не ослаблялись):**
- метрика определена как `Info("upcp_app")` → тест сверяет `upcp_app_info`;
- у `aspect-reviewer.md` сентинел `чисто` жил вне блока формата → строка
  добавлена внутрь блока (роль, а не тест).

**Green:**

```text
$ python -m pytest backend/tests/test_agent_role_catalog.py \
    test_public_export_contracts.py test_version_consistency.py \
    test_ci_track_config.py -q
45 passed, 1 warning

$ python -m pytest backend/tests -q --tb=line -x -n auto
1691 passed, 545 warnings in 20.90s

$ ruff check backend
All checks passed!
```

**Граница коммитов проверена в чистом worktree:**

```text
$ git worktree add /tmp/red-0205 2a07906 && pytest <4 файла>
3 failed, 42 passed
  FAILED test_aspect_reviewer_fanout_compatibility
  FAILED test_qa_engineer_pins_canonical_commands
  FAILED test_app_info_metric_reads_the_single_version_source
$ git worktree remove /tmp/red-0205 --force
```

Красный коммит `2a07906` (тесты) → зелёный `4633de9` (реализация).

**AC1:** пункты 1/2/3/7/9/10 закрыты тестами; пункты 4/5/6/8 — решения
D2–D5 в Design. **AC2:** `grep -c '^def test_'` по каталогу = **21**
(было 16, проверок не убавлено), все зелёные. **AC3:** диф —
`backend/tests/*`, `backend/app/main.py` (значение метрики то же:
`0.22.0`), `.qwen/agents/{qa-engineer,aspect-reviewer}.md` (содержание,
tools/model не менялись), доки.

## DoD

- [x] AC1–AC3 с evidence.
- [x] PROJECT_STATUS/CHANGELOG.
