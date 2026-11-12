# TASK-0201 — KB eval: golden-запросы, recall@5/MRR, CI-гейт

**Spec:** `specs/SPEC-0034-knowledge-base.md`
**Design:** `design/DESIGN-0034-knowledge-base.md`
**Status:** ready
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

- [ ] AC1–AC4 с evidence.
- [ ] Design approved до кода.
- [ ] PROJECT_STATUS/CHANGELOG.
