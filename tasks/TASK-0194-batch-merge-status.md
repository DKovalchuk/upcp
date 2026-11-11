# TASK-0194 — Batch merges: status и changelog

**Spec:** `specs/SPEC-0031-batch-merges.md`
**Design:** `design/DESIGN-0031-batch-merges.md` §2.6
**Status:** DONE 2026-11-08
**Level:** standard
**Depends on:** TASK-0193
**Created:** 2026-11-08

## Goal

Зафиксировать batch-процесс в статусе проекта и changelog, приложить
evidence V1–V5.

## Non-goals

- Не менять правила и шаблон (TASK-0193).
- Не бампать версию: CHANGELOG — `[Unreleased]`.

## Design

| Файл | Изменение |
|------|-----------|
| `PROJECT_STATUS.md` | блок «Process — Batch merges»: дата, SPEC-0031, DESIGN-0031, лимиты 2–5/область/48 ч, gate только на develop, ссылки на TASK-0193/0194/0195 |
| `CHANGELOG.md` | `[Unreleased] → ### Process — Batch merges`: 4–6 пунктов |

## Acceptance Criteria

- **AC1.** В `PROJECT_STATUS.md` есть блок с датой и ссылками.
- **AC2.** В `CHANGELOG.md` есть запись под `[Unreleased]`, версия не менялась.
- **AC3.** Приложены V1–V5.
- **AC4.** Diff — только документация.

## Verification

- `grep -nE "Batch merges|SPEC-0031" PROJECT_STATUS.md CHANGELOG.md`
- `git diff --stat` — только `*.md`
- `wc -l` для изменённых доков

## Refactor check

Не требуется: статусные документы следуют существующему формату.

## Open questions

Нет.

## Design gate

- Level: standard
- Design: `design/DESIGN-0031-batch-merges.md` §2.6
- Red evidence: n/a (docs-only)
- Open questions: 0
- Approved: Dmitry 2026-11-08 — "Утверждаю — реализуй" (inherited from SPEC-0031)

## DoD

- [x] AC1–AC4 выполнены.
- [x] Evidence приложен.
- [x] Статус задачи и PROJECT_STATUS синхронизированы.

## Evidence

- `PROJECT_STATUS.md:16-22` — блок «Process — Batch merges»: дата, SPEC-0031,
  DESIGN-0031, лимиты, gate на develop, TASK-0195 backlog.
- `CHANGELOG.md:10-14` — секция `### Process — Batch merges` под
  `[Unreleased]`; `pyproject.toml`/`package.json` не менялись (0.22.0).
- V1–V5 из TASK-0193; `git diff --stat` — только документация.
