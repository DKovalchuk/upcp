# TASK-0224 — runbook контура, INDEX и правила промоушена

**Spec:** `specs/SPEC-0036-race-hunting-contour.md`
**Design:** `design/DESIGN-0036-race-hunting-contour.md` (D7, §2.5)
**Status:** done — AC1–AC4 закрыты 2026-11-24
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

- [x] **AC1** Runbook проходим «с нуля»: по шагам поднимается стенд, идёт
      smoke-прогон, читается отчёт (проверено вторым человеком/агентом).
- [x] **AC2** Правила промоушена описаны и совпадают с AGENTS §4.1/§6.
- [x] **AC3** Навигация: `docs/INDEX.md`, testing-standards и
      ci-quality-gates ссылаются на `race-hunting.md` и SPEC-0036.
- [x] **AC4** `${AGENTS.md}` не изменён; лимит 400 строк соблюдён.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `scripts/kb_sync_docs.py --check`, `gen_contracts.py --check` | CI-check | AC3 |
| T2 | проход по runbook | manual | AC1, AC2 |

## As-built (2026-11-24)

- `docs/ops/race-hunting.md` — runbook: что это / чего не делает, быстрый
  старт (стенд `upcp-race`, порты, сев, прогон, снос), CLI и коды выхода,
  чтение `findings.json` и `repro.sh`, находка → задача, промоушен (D7),
  где запускается (гейт/ночь/руками), как выключить, журнал, стоимость.
- `docs/INDEX.md` — строка `ops/race-hunting.md`.
- `docs/09-testing-standards.md` — раздел «6. Concurrency (race) tests»:
  чем отличается от perf и chaos, классы/оракулы, требование «проба обязана
  быть красной», вердикты, политика гейта.
- `docs/ops/ci-quality-gates.md` — догон до TASK-0223: race в tier-таблице
  (develop smoke / nightly full), в логике `GATE` (`RC_RACE=1` гейтит,
  `2` — warning), в шагах 4–5, в артефактах.

## Evidence

- AC1 (проход «с нуля»): команды быстрого старта — ровно та
  последовательность, которой поднимались стенды при закрытии TASK-0227 и
  TASK-0290 (compose-project `upcp-race`, app :38084, seeder, runner,
  снос); расхождений с runbook нет.
- AC2: правила промоушена — §6 runbook, совпадают с DESIGN-0036 D7 и
  AGENTS §4.1/§6 (сценарий в постоянный набор только при подтверждённой
  находке).
- AC3: `python scripts/kb_sync_docs.py --check` → `library notes: OK (8
  pinned)`; `gen_contracts.py --check` → `contracts: OK`; все три навигации
  ссылаются на `ops/race-hunting.md`.
- AC4: `AGENTS.md` не изменён (`git diff --stat AGENTS.md` пуст), 400 строк
  не нарушены.

## Design gate

- Level: standard (наследует DESIGN-0036)
- Design: `design/DESIGN-0036-race-hunting-contour.md`
- Red evidence: n/a — документация; проверка V1–V3 (runbook, навигация, линт)
- Open questions: 0
- Approved: наследуется из SPEC-0036 — Dmitry 2026-11-13 «Согласен. Подтверждаю.»
