# TASK-0224 — runbook контура, INDEX и правила промоушена

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (D7, §2.5)
**Status:** ready
**Level:** standard
**Branch:** `feature/TASK-0224-race-runbook`
**Created:** 2026-11-13
**Depends on:** TASK-0223

## Goal

Контуром можно пользоваться без автора: что запускать, как читать отчёт,
как завести задачу из находки, как промоутить сценарий в постоянный набор
и как выключить контур.

## Non-goals

- Не дублировать таксономию: она остаётся в SPEC-0036/DESIGN-0036.

## Scope

- `docs/ops/race-hunting.md` — runbook: запуск (schedule/manual/CLI), чтение
  `findings.json`, классификация, repro, промоушен (D7), журнал прогонов,
  откат (`RC_RACE` → report-only → удалить вызов).
- `docs/INDEX.md` — строка в навигации; `docs/09-testing-standards.md` —
  раздел о конкурентных тестах (чем отличаются от perf/chaos);
  `docs/ops/ci-quality-gates.md` — tier-таблица с `race`.
- `PROJECT_STATUS.md` — итоговая запись SPEC-0036.

## Acceptance criteria

- [ ] **AC1** Runbook проходим «с нуля»: по шагам поднимается стенд, идёт
      smoke-прогон, читается отчёт (проверено вторым человеком/агентом).
- [ ] **AC2** Правила промоушена описаны и совпадают с AGENTS §4.1/§6.
- [ ] **AC3** Навигация: `docs/INDEX.md`, testing-standards и
      ci-quality-gates ссылаются на `race-hunting.md` и SPEC-0036.
- [ ] **AC4** `${AGENTS.md}` не изменён; лимит 400 строк соблюдён.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `scripts/kb_sync_docs.py --check`, `gen_contracts.py --check` | CI-check | AC3 |
| T2 | проход по runbook | manual | AC1, AC2 |

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: n/a — документация; проверка V1–V3 (runbook, навигация, линт)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»
