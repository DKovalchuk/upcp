# TASK-0197 — Правила ветвления: track/spike, каденс, slice-MR, спайки

**Spec:** `specs/SPEC-0032-branch-graph.md`
**Design:** `design/DESIGN-0032-branch-graph.md`
**Status:** in_progress
**Level:** standard
**Depends on:** TASK-0196
**Created:** 2026-11-11

## Goal

Зафиксировать процесс работы с треками и спайками там, где его читают:
`docs/10-git-conventions.md` + INDEX + PROJECT_STATUS, включая обязательный
time-box спайка и каденс синхронизации.

## Non-goals

- Не менять CI (TASK-0196).
- Не менять batch-правила SPEC-0031 и hotfix-поток.
- Не заводить регламент для нескольких владельцев треков.

## Design

| Файл | Изменение |
|------|-----------|
| `docs/10-git-conventions.md` | раздел Track/Spike: создание из `develop`, каденс merge 1–2 дня, slice-MR через batch, promote, time-box (обязательное поле, без дефолта), удаление спайка, ревью треков 1–2 недели |
| `docs/INDEX.md` | строка про track/spike в описании `10-git-conventions.md` |
| `PROJECT_STATUS.md` | блок «Process — track/spike» с датой и ссылками |
| `CHANGELOG.md` | `[Unreleased] → ### Process — track/spike` |
| `docs/ops/merge-batches.md` | одна строка: slice-MR входят в batch как обычные MR |

## Acceptance Criteria

- **AC1.** `docs/10` описывает `track/*`, `spike/*`, каденс, slice-MR,
  promote и time-box (SPEC AC4).
- **AC2.** Time-box — обязательное поле задачи-спайка, без дефолта
  (SPEC R6, решение 2026-11-11).
- **AC3.** Поведение при простое > 1 недели описано как ручное решение
  владельца (DESIGN D7).
- **AC4.** INDEX/PROJECT_STATUS/CHANGELOG синхронизированы; diff — docs-only.

## Verification

| # | Проверка | Метод |
|---|----------|-------|
| V4 | Раздел и ссылки | `grep -nE "track/<|spike/<|time-box|slice-MR" docs/10-git-conventions.md docs/INDEX.md` |
| V5 | Spike demo | `spike/pilot-*`: отчёт в задаче, ветка удалена, код не влит целиком |
| V8 | Docs-only | `git diff --stat` |

Red evidence: n/a — docs-only, P12 exception; проверка V4/V5.

## Refactor check

| Триггер | Решение |
|---------|---------|
| `docs/10` > 120 строк | детали в `docs/ops/`, в docs/10 — указатель |
| Дублирование с merge-batches | один указатель, не копия |

## Open questions

Нет.

## Design gate

- Level: standard
- Design: `design/DESIGN-0032-branch-graph.md` §2, §3
- Red evidence: n/a — docs-only (V4/V5)
- Open questions: 0
- Approved: Dmitry 2026-11-11 — "Хорошо, утверждаю!" (DESIGN-0032, наследуется)

## DoD

- [ ] AC1–AC4 с evidence.
- [ ] Design approved (наследование от TASK-0196/SPEC-0032).
- [ ] PROJECT_STATUS и задача синхронизированы.
- [ ] Multi-factor analysis.
