# DESIGN-0030 — Design Gate: как встроить правило в процесс

**Spec:** `specs/SPEC-0030-design-gate.md`
**Level:** feature
**Status:** APPROVED 2026-11-08 — implementation in progress
**Owner:** Dmitry
**Approved:** Dmitry 2026-11-08 — "Утверждаю — реализуй"

> Правило умеренной детализации: здесь контракты, секции и решения.
> Будущий код и полные тексты правил не дублируются — они появятся в
> `AGENTS.md` и `docs/04-spec-flow.md` после approval.

## 1. Текущее состояние

### 1.1 Карта процесса (сверено с файлами 2026-11-08)

| Файл | Строки | Роль сегодня | Пробел |
|------|--------|--------------|--------|
| `AGENTS.md` §4 | 111–136 | Spec Flow: Idea → Spec → **Optional Design** → Tasks → Tests → Implementation | design необязателен; нет approval; нет уровней |
| `AGENTS.md` §6 | 168–189 | TDD: red → green → refactor | не сказано, что red можно до approval, а production-код нельзя |
| `AGENTS.md` §7 | 190–205 | DoD: AC, tests, docs, evidence | нет пункта «design approval до первого production-кода» |
| `AGENTS.md` §10 | 260–273 | Stop conditions | нет остановки при отсутствии/расхождении дизайна |
| `AGENTS.md` §11 | 274–292 | Формат финального ответа | нет строки `Design:` |
| `AGENTS.md` §12 | 293–304 | Multi-factor analysis после работы | нет pre-implementation анализа как части gate |
| `docs/04-spec-flow.md` | 88 | Мини-шаблоны спеки/задачи и 4 правила | нет lifecycle, уровней, чек-листа завершения, approval, reopen |
| `prompts/01-task-implementation-template.md` | 56 | Промпт агенту: read task → red → green → verify | нет preflight «design approved?» |
| `docs/templates/` | — | отсутствует | нет шаблонов SPEC/DESIGN/TASK |
| `design/` | — | отсутствует | негде хранить feature-дизайн |
| `docs/INDEX.md` | 115 | Навигация по докам | нет строк про шаблоны и design |
| `bootstrap_upcp.py` | 2103 | Генератор scaffold: встроенные копии AGENTS/docs/04/prompts | копии уже отстают; синхронизация — TASK-0192 |

### 1.2 Как задача проходит сегодня

```text
запрос → spec (если большая) → task file → red test → implementation
                              ↑
                 design отсутствует или живёт в голове агента
```

Дмитрий видит AC и итоговый отчёт, но не видит: где в коде точка входа,
какие слои затрагиваются, какие контракты меняются, какие альтернативы
отвергнуты и почему. Вмешаться можно только постфактум — в ревью diff.

### 1.3 Релевантные ограничения

- `AGENTS.md` — stable cached prefix: новые правила добавляются внутрь §4
  как §4.1, без перенумерации существующих разделов.
- Лимиты размера: docs ≤ 250 строк, code/tests ≤ 300.
- DDD: задача ≤ 1 bounded context; cross-context — только feature.
- Секреты и продуктовые контракты не затрагиваются (docs-only).

## 2. Целевое устройство

### 2.1 `AGENTS.md` — компактные обязательные правила (~60 строк)

Добавить **§4.1 Design Gate** после текущего блока правил §4:

- lifecycle: Spec → Design → red tests → review → APPROVED → green →
  verify → review → done;
- таблица трёх уровней (micro / standard / feature) и «сомневаешься —
  выбирай выше»;
- жёсткие запреты: production-код до approval; approval только от Дмитрия;
- формат approval-блока (ссылка на полный протокол в `docs/04`);
- reopen-правило и emergency-путь;
- ссылка на P1–P17 и шаблоны.

Точечные правки:

| Раздел | Изменение |
|--------|-----------|
| §4 flow | `Optional Design` → `Design (mandatory for standard/feature)` |
| §6 | red-тесты можно до approval; production-код — только после |
| §7 DoD | + design artifact, approval до первого production-кода, as-built отклонения, решение по рефакторингу |
| §10 | + stop: нет дизайна/approval; открытый TBD; расхождение с дизайном; триггер рефакторинга без решения |
| §11 | + строка `Design:` в финальном отчёте |
| §12 | design review = pre-implementation multi-factor analysis; post-implementation анализ сохраняется |

### 2.2 `docs/04-spec-flow.md` — полный протокол (~200 строк)

Структура:

1. Lifecycle и статусы (`backlog → design → ready → in_progress → blocked → done`).
2. Уровни и артефакты (таблица из спеки §5).
3. Расположение артефактов (`specs/`, `design/`, `tasks/`, `docs/templates/`).
4. Что обязан содержать дизайн (карта кода, target, контракты, данные,
   последовательности, тесты, observability, security, config).
5. Правило умеренной детализации.
6. Review packet: 9 блоков в фиксированном порядке.
7. Approval protocol, формат блока, reopen, emergency.
8. **P1–P17** — критерии завершения планирования, каждый бинарен, с колонкой
   Evidence.
9. Триггеры рефакторинга и три варианта решения.
10. Примеры micro / standard / feature (по 5–8 строк).
11. Чек-лист перед переходом `design → ready`.

### 2.3 Шаблоны `docs/templates/`

| Файл | Секции |
|------|--------|
| `SPEC-template.md` | header (status/owner/design/tasks), Problem + evidence, Goal, Non-goals, Requirements (GWT), AC, Risks, DoD |
| `DESIGN-template.md` | header, Current state (карта кода, поток, данные, тесты, smells), Target (компоненты, контракты, данные/миграции, sequences), Decisions D1..Dn + alternatives, Test matrix, Observability/security/config, Refactoring assessment, Rollout/rollback, Task decomposition, Open questions, Approval log |
| `TASK-template.md` | header (spec/design/level/status/branch), Goal/Non-goals, `## Design` (standard) или `## Micro-design` (micro), AC, Test matrix, Refactor check, Open questions, `## Design gate`, DoD, Evidence |

Все три — ≤ 150 строк, только структура и подсказки, без примеров кода.

### 2.4 `prompts/01-task-implementation-template.md`

Preflight в начало:

```text
1. Read the task and its design.
2. If level is standard/feature and the Design gate is not APPROVED → stop.
3. Red tests are allowed before approval; production code is not.
4. After approval: red → green → verify.
```

Финальный вывод дополняется строкой `Design:`.

### 2.5 `docs/INDEX.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`

- INDEX: строки про `04-spec-flow.md` (обновлённое назначение), три шаблона,
  `design/`.
- PROJECT_STATUS: короткий блок «Process — Design Gate» со ссылкой на
  SPEC-0030 / DESIGN-0030 и датой.
- CHANGELOG: `[Unreleased] → ### Process — Design Gate (SPEC-0030, TASK-0190/0191)`.

## 3. Решения и альтернативы

| ID | Решение | Почему |
|----|---------|--------|
| D1 | Три уровня строгости: micro / standard / feature | сохранить скорость на мелочах и строгость на фичах (ответ Дмитрия 2026-11-08) |
| D2 | Гибрид: feature → `design/DESIGN-XXXX-*.md`, standard → `## Design` в задаче | спеки не раздуваются; у фичи есть единый обзорный документ |
| D3 | Red-тесты разрешены до approval, production-код — нет | тесты — форма спецификации; ответ Дмитрия 2026-11-08 |
| D4 | Approval только от Дмитрия, явной фразой, записанной в артефакте | traceability; «ок» без review не считается |
| D5 | Умеренная детализация: контракты и решения, без будущего кода | не дублировать реализацию; дизайн читается за 10–15 минут |
| D6 | P1–P17 — единственное определение «планирование завершено» | бинарность и evidence вместо ощущений |
| D7 | Триггеры рефакторинга + три варианта решения + срок долга | отвечает на «когда делать рефакторинг»; долг не молчаливый |
| D8 | Docs-only; без изменений product-кода/БД/API/auth; версия не бампается | прецедент TASK-0160; CHANGELOG в Unreleased, bump — со следующим релизом |
| D9 | Догфудинг: эта спека сама проходит новый gate | правило проверено на себе до объявления обязательным |

### Рассмотренные альтернативы

| Альтернатива | Почему отклонена |
|--------------|------------------|
| Единый полный gate для всех работ | бюрократия на опечатках и однострочных фиксах |
| Весь дизайн внутри спеки/задачи | спеки > 250 строк, плохо читаются и ревьюятся |
| Запретить red-тесты до approval | противоречит решению Дмитрия: тесты — часть дизайна |
| Сразу реализовать gate в продукте UPCP (статус `design`, поле approval) | отдельная продуктовая спека; сейчас нужно правило процесса |
| Синхронизировать `bootstrap_upcp.py` в этой же работе | большой механический diff, отдельный риск; TASK-0192 |

## 4. Тесты и верификация

Изменение docs-only, поведения нет → **P12 exception**: red-тесты не
пишутся. Верификация:

| # | Проверка | Команда/метод |
|---|----------|---------------|
| V1 | Обязательные заголовки и фразы присутствуют | `grep -nE "Design Gate|P1|APPROVED by Dmitry" AGENTS.md docs/04-spec-flow.md` |
| V2 | Все ссылки на пути существуют | цикл `test -f` по путям из новых доков |
| V3 | Нет продуктового diff | `git diff --stat` — только docs/specs/design/tasks/prompts |
| V4 | Шаблон заполняется без чтения кода | walkthrough: заполнить TASK-template для учебной micro-задачи |
| V5 | Лимиты размера | `wc -l` для AGENTS прироста, docs/04 ≤ 250, шаблоны ≤ 150 |
| V6 | Согласованность §4.1 ↔ docs/04 ↔ prompts/01 | ручная сверка по чек-листу P1–P17 |

## 5. Рефакторинг

| Триггер | Есть? | Решение |
|---------|-------|---------|
| Дублирование правил в `bootstrap_upcp.py` | да, уже сейчас | **TASK-0192** (backlog, зависит от 0190); долг виден, срок — до следующего scaffold-изменения |
| `AGENTS.md` > 300 строк | станет ~360 | принято: AGENTS — operating manual, полный протокол вынесен в docs/04; пересмотреть при > 400 |
| `docs/04` > 250 строк | риск | держать ≤ 250, примеры вынести в шаблоны |
| Дублирование шаблонов и docs/04 | риск | шаблоны — только структура; правила — только в docs/04 |

## 6. Rollout и rollback

1. Merge docs в `develop` после approval.
2. Анонс: новое правило действует со следующей standard/feature задачи.
3. Первые 2 недели — retrospective checkpoint: не слишком ли тяжёл gate,
   не уходят ли micro в standard.
4. Rollback: revert docs-коммита; продуктовый код не затронут.

## 7. Декомпозиция

| Task | Scope | Зависит | Статус |
|------|-------|---------|--------|
| TASK-0190 | AGENTS §4.1 + §6/§7/§10/§11/§12; docs/04; шаблоны; prompts/01; INDEX | — | design (review pending) |
| TASK-0191 | PROJECT_STATUS + CHANGELOG + V1–V6 evidence | 0190 | backlog |
| TASK-0192 | bootstrap sync | 0190 | backlog |

## 8. Открытые вопросы

Нет. Вопросы Q1–Q3 (уровни, артефакты, red-фаза) закрыты Дмитрием
2026-11-08.

## 9. Approval log

| Дата | Событие | Кто | Формулировка |
|------|---------|-----|--------------|
| 2026-11-08 | Q1–Q3 answered | Dmitry | 3 уровня; гибрид с умеренной детализацией; red-тесты — часть дизайна |
| 2026-11-08 | Design вынесен на review | Agent | этот документ + SPEC-0030 |
| 2026-11-08 | APPROVED | Dmitry | "Утверждаю — реализуй" |
