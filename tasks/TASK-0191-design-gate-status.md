# TASK-0191 — Design Gate: status и changelog

**Spec:** `specs/SPEC-0030-design-gate.md`
**Design:** `design/DESIGN-0030-design-gate.md` §2.5
**Status:** DONE 2026-11-08
**Level:** standard
**Depends on:** TASK-0190
**Created:** 2026-11-08

## Goal

Зафиксировать Design Gate в статусе проекта и changelog, приложить
evidence проверок V1–V6 из дизайна.

## Non-goals

- Не менять правила и шаблоны (TASK-0190).
- Не бампать версию: CHANGELOG — `[Unreleased]`, bump — со следующим
  релизом (D8).

## Design

| Файл | Изменение |
|------|-----------|
| `PROJECT_STATUS.md` | блок «Process — Design Gate» после header: дата, SPEC-0030, DESIGN-0030, три уровня, обязательность approval, ссылки на TASK-0190/0191/0192 |
| `CHANGELOG.md` | `[Unreleased] → ### Process — Design Gate`: 5–7 пунктов (уровни, гибридные артефакты, P1–P17, approval/reopen, red-before-approval, refactoring triggers, bootstrap debt) |

## Acceptance Criteria

- **AC1.** В `PROJECT_STATUS.md` есть блок с датой 2026-11-08 и ссылками на
  спеку, дизайн и задачи.
- **AC2.** В `CHANGELOG.md` есть запись под `[Unreleased]` без изменения
  версии в `pyproject.toml`/`package.json`.
- **AC3.** В задаче приложены результаты V1–V5: `rg`, `test -f`,
  `git diff --stat`, `wc -l`, walkthrough.
- **AC4.** `git diff --stat` показывает только документацию.

## Verification

- `rg -n "Design Gate\|SPEC-0030" PROJECT_STATUS.md CHANGELOG.md`
- `git diff --stat` — только `*.md`
- `wc -l` для новых/изменённых доков

## Refactor check

Не требуется: статусные документы следуют существующему формату.

## Open questions

Нет.

## Design gate

- Level: standard
- Design: `design/DESIGN-0030-design-gate.md` §2.5
- Red evidence: n/a (docs-only) — verification выше
- Open questions: 0
- Approved: Dmitry 2026-11-08 — "Утверждаю — реализуй" (inherited from SPEC-0030)

## DoD

- [x] AC1–AC4 выполнены.
- [x] Evidence приложен.
- [x] Статус задачи и PROJECT_STATUS синхронизированы.

## Evidence

- `PROJECT_STATUS.md:7-13` — блок «Process — Design Gate» с датой, SPEC-0030,
  DESIGN-0030, правилами и долгом TASK-0192.
- `CHANGELOG.md:10-16` — секция `### Process — Design Gate` под `[Unreleased]`;
  `pyproject.toml`/`package.json` не менялись (0.22.0).
- V1–V5 из TASK-0190 (см. evidence там); `git status` — только docs.
