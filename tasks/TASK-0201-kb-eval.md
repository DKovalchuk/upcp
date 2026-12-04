# TASK-0201 — KB eval: golden-запросы, recall@5/MRR, CI-гейт

**Spec:** `specs/SPEC-0034-knowledge-base.md`
**Design:** `design/DESIGN-0034-knowledge-base.md`
**Status:** DONE 2026-11-12
**Level:** standard
**Depends on:** TASK-0200
**Created:** 2026-11-11

## Goal

Сделать качество ретрива измеримым: golden-набор по четырём источникам,
детерминированный локальный поиск и CI-гейт recall@5/MRR.

## Non-goals

- Не вводить LLM-as-judge (SPEC D / eval framework).
- Не строить pgvector: слой 2 — по триггерам DESIGN-0034 D5.
- Не менять формат `docs/contracts`.

## Design

| Файл | Изменение |
|------|-----------|
| `scripts/kb_search.py` | BM25-lite + path boosts, контракт `search_kb` |
| `tests/kb/golden/kb_queries.json` | 25 запросов: docs 10, library notes 6, experience 6, conflicts 3 |
| `tests/kb/test_golden_eval.py` | recall@5 + MRR, JUnit, пороги 0.80/0.60 |
| `.gitlab-ci.yml` | job `kb:eval` (test stage, needs backend:lint, JUnit) |

## Acceptance Criteria

- **AC1.** `python -m pytest tests/kb` считает recall@5 и MRR и пишет JUnit.
- **AC2.** На golden-наборе recall@5 ≥ 0.80, MRR ≥ 0.60; baseline
  зафиксирован в задаче.
- **AC3.** CI `kb:eval` зелёный на MR/develop/main; при регрессе падает и
  перечисляет проваленные запросы.
- **AC4.** `kb_search` не делает сетевых вызовов и не требует БД.

## Verification

| # | Проверка | Метод |
|---|----------|-------|
| V1 | Red | тест до `kb_search.py` — import error |
| V2 | Green | прогон `tests/kb`, метрики в выводе/JUnit |
| V3 | CI | job `kb:eval` в MR-пайплайне, артефакт JUnit |
| V4 | Регресс | искусственно сломать запрос — гейт красный |

Red: тест пишется первым, `kb_search` ещё нет.

## Refactor check

| Триггер | Решение |
|---------|---------|
| `kb_search.py` > 200 строк | вынести индексирование в отдельный модуль |
| Порог ниже baseline | понижать только решением Дмитрия в TASK-0201 |

## Design gate

- Level: standard
- Design: `design/DESIGN-0034-knowledge-base.md` §2.1–2.2
- Red evidence: отсутствие `kb_search.py` (import error)
- Open questions: 0
- Approved: Dmitry 2026-11-11 — "Подтверждаю. Поехали!" (DESIGN-0034, наследуется)

## DoD

- [x] AC1–AC4 с evidence.
- [x] Design approved до кода.
- [x] PROJECT_STATUS/CHANGELOG.

## Evidence

- **Red** — до `kb_search.py`: `pytest tests/kb` → collection error
  (`ModuleNotFoundError: scripts.kb_search`), 4 теста не собирались.
- **AC1** — `python -m pytest tests/kb -q --junitxml=kb-eval.xml -o addopts=`
  считает метрики; локально **4 passed**, JUnit пишется.
- **AC2 (baseline)** — **recall@5 = 0.980**, **MRR = 0.827** на 25
  golden-запросах (9 docs, 4 contracts, 8 kb notes, 4 experience); пороги
  0.80/0.60; проваленных запросов нет. Пороги не снижались: красные прогоны
  чинили скорером — стеммина множественного числа, разделение
  `field_validator`, стемминг токенов имени файла (каждый фикс менял
  recall/MRR вверх, не порог).
- **AC3 (CI)** — пайплайн MR **#641**: job `kb:eval` **success**
  (`4 passed`, артефакт JUnit), `docs:contracts` success. Регрессия ловится
  assert'ом порога и assert'ом «нет проваленных запросов».
- **AC4 (без сети/БД)** — `kb_search.py` использует только stdlib
  (`json/math/re/sys/functools/pathlib`); контракт-тест проверяет лимит
  `top_k` и фильтр `sources`; сетевых вызовов и подключений к БД нет.
- **Delivery** — MR **!143** (3 атомарных коммита).

## Multi-factor analysis (2026-11-12)

| Аспект | Результат |
|--------|-----------|
| Требования | AC1–AC4 покрыты; все 4 источника в golden-наборе; контракт `search_kb` готов под layer 2 |
| Архитектура | скорер отделён от теста и CI; `tests/kb` вне `backend/tests` (D8) |
| Производительность | корпус ~295 файлов индексируется за ~1 с; тест 2 с |
| Безопасность | только чтение; без сети, БД, exec; артефакты без секретов |
| Надёжность/наблюдаемость | JUnit с метриками в CI; список проваленных запросов в assert-сообщении |
| Тесты | 4 теста: покрытие источников, recall, MRR, контракт/фильтр; красные прогоны доказывают чувствительность |
| Документация | PROJECT_STATUS/CHANGELOG; триггеры layer 2 уже в `docs/kb/README.md` |
| Долг | LLM-судья — SPEC D; пороги пересматриваются baseline-прогоном |
