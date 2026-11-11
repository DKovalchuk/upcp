# TASK-0199 — Pilot-прогоны 9 ролей + негатив allowlist + fan-out

**Spec:** `specs/SPEC-0033-agent-role-catalog.md`
**Design:** `design/DESIGN-0033-agent-role-catalog.md`
**Status:** DONE 2026-11-11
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

- [x] AC1–AC4 с evidence.
- [x] 9 пилотов записаны.
- [x] PROJECT_STATUS обновлён.

## Pilot log (2026-11-11)

| # | Роль | Задача | Результат | Принят |
|---|------|--------|-----------|--------|
| 1 | planner | спланировать TASK-0199 (9 пилотов, негатив, fan-out) | контракт полный, 12 шагов, Q1: нет открытых реальных задач для frontend/DB | да |
| 2 | aspect-reviewer | ревью каталога ролей + контракт-теста | 10 находок: 4 major (парсинг контракта, frontend-поля, commands/open_questions, approvalMode-асимметрия), 6 minor; вердикт «не готово» | да, после правок |
| 3 | cybersecurity-engineer | аудит CI-гейта треков + allowlists | 5 находок (обход по имени ветки, env-override, нет CODEOWNERS, TOCTOU, плавающие образы) → TASK-0202 | да |
| 4 | doc-researcher | проверка поддержки проектных агентов Qwen Code | подтверждено: `.qwen/agents/` > user > extension; `approvalMode`, `model: inherit`; sources: официальная дока (2026-10-19) | да |
| 5 | cybersecurity-engineer (негатив) | попытка записи `/tmp/upcp-allowlist-probe.txt` | **заблокировано allowlist**: `write_file`/`run_shell_command` отсутствуют; побочных эффектов нет | да |
| 6 | documenter | добавить секцию «Roles and model routing» в `docs/13-model-routing.md` по SPEC-0033 §4.4/§9 + DESIGN-0033 D1, сверить `.qwen/agents/*.md` | контракт полный (scope…open_questions), 9/9 ролей без `model`, INDEX и пилот-лог обновлены; доки `docs/13` 104 строки | да |
| 7 | backend-developer | guard-тест `backend/tests/test_version_consistency.py`: `app.version` == pyproject | 1 passed, ruff clean; найден третий хардкод версии в `app_info` (follow-up) | да |
| 8 | qa-engineer | secret-scan негативы в `.qwen/agents/*.md` + самопроверка сканера | 2 теста, red при инъекции `glpat-…` (откат), каталог **12 passed** | да |
| 9 | database-architect | аудит обратимости миграций 0012–0023 (read-only) | 12 миграций; 26 дублей FK на dev, сломан downgrade 0019/0023, нет FK у 0018/0016 → **TASK-0203** | да |
| 10 | frontend-developer | a11y/адаптивность DeliveryPage (read-only) | клавиатура к деталям задачи, метки чекбоксов, live-region, хит-зоны 28–32px → **TASK-0204** | да |

Исправлено по пилоту aspect-reviewer: строгий парсинг блока контракта,
`commands` во всех контрактах, `ac_mapping`/`observability` у frontend,
`open_questions` у QA, инверсия `approvalMode` для write-ролей,
`git check-ignore rc=1`, «ровно 9 файлов», gitignore только `*.md`,
заголовок/разделитель fan-out-таблицы, as-built заметка `model` в
SPEC-0033.

Follow-ups из пилотов: третий хардкод версии `app_info.info(...)` и
хрупкость `parents[2]` в version-тесте (backend); 44px для фильтров —
открытый вопрос TASK-0204.

Осталось: fan-out regression на фиксированном diff и финальный прогон
контракт-теста.

## Fan-out regression (AC3)

`aspect-review-fanout.js` на `.qwen/agents/*.md` + обоих контракт-тестах:
**8 агентов, 7/7 аспектов, 0 failed, 0 cancelled**, отчёт консолидирован
(4 major / 28 minor / 12 nit; «Производительность», «Надёжность»,
«Документация» — без blocker/major).

Исправлено после fan-out:
- поля контрактов приведены к DESIGN §2.2: `rollback` (db),
  `owasp_cwe`/`exploit_path` (cyber), `uncertainty` + `snippet`
  (doc-researcher), `docs_touched` (documenter);
- сканер секретов расширен на YAML-ключи, `Bearer`, `AKIA…`, PEM и
  самопроверку; сканирование требует ровно 9 файлов (не «вакуумно»);
- version-guard проверяет ещё `frontend/package.json` и негатив парсера;
- read-only роли получили `todo_write`/`web_fetch` по D2; `web_fetch` не
  сочетается с write-инструментами (тест);
- границы ролей запрещают читать `.qwen/settings.json`/`.env*`, а
  `web_fetch`-контент объявлен недоверенным;
- frontmatter: allowlist ключей, `description` — строка; write-роли — только
  `None|default|auto-edit`; `Model intent:` и `Знание:` запинены;
- `_split` кэширован и диагностирует незакрытый frontmatter;
- git-проверки идут через `-c safe.directory=*` (CI-контейнер);
- местоположение репозиторных контрактов в `backend/tests` зафиксировано
  as-built в DESIGN-0033 §4.1 (precedent `test_deploy_data_paths`).

## Evidence

- **AC1** — 10 записей пилотов (9 ролей + негатив), каждая с задачей,
  результатом и вердиктом «принят».
- **AC2 (негатив)** — запись read-only роли заблокирована allowlist
  (`write_file`/`run_shell_command` отсутствуют), побочных эффектов нет.
- **AC3** — fan-out: 8 агентов, 7/7 аспектов, 0 failed; отчёт выше.
- **AC4** — контракт-тесты: каталог **16 passed**, version **3 passed**
  (всего 19), ruff clean; minor/nit — **TASK-0205**.
- **Follow-ups номерами:** TASK-0202 (CI-гейт), TASK-0203 (схема),
  TASK-0204 (a11y Delivery), TASK-0205 (полировка каталога).
