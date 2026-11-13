# TASK-0195 — Retrospective: эффективность batch merges

**Spec:** `specs/SPEC-0031-batch-merges.md`
**Design:** `design/DESIGN-0031-batch-merges.md` §6
**Status:** backlog
**Level:** micro
**Depends on:** TASK-0193
**Trigger:** 2 завершённых батча или 2 недели после rollout
**Created:** 2026-11-08

> **2026-11-13:** закрылся первый батч
> `BATCH-20261112-dev-infra-hardening` (develop `e628788`). Триггер
> **ещё не сработал**: нужен 2-й батч либо 2 недели после rollout
> 2026-11-08 → не позднее **2026-11-22**. Метрики к заполнению в
> журнале `docs/ops/merge-batches.md` §8.

## Goal

Проверить, даёт ли батчинг ожидаемую экономию, и скорректировать лимиты.

## Non-goals

- Не менять процесс без данных.
- Не автоматизировать сбор метрик в CI.

## Micro-design

- What: собрать из `docs/ops/merge-batches.md` число develop-пайплайнов,
  длительность `quality:gate`, сбои и время жизни батчей до/после.
- Where: `docs/ops/merge-batches.md`, история пайплайнов GitLab.
- Verify: таблица «до/после» + решение: оставить лимиты / сузить / расширить.

## Acceptance Criteria

- [ ] **AC1** Таблица метрик по 2+ батчам.
- [ ] **AC2** Сравнение с периодом до батчинга (число develop-пайплайнов).
- [ ] **AC3** Решение по лимитам 2–5 / 48 ч зафиксировано в задаче или новой
      спеке.

## Verification

- Ссылки на пайплайны и записи журнала.
- `grep` по журналу для числа батчей.

## Refactor check

Если батчи не дают экономии — пересмотреть процесс (reopen SPEC-0031), не
держать ритуал ради ритуала.

## Open questions

Нет.

## Design gate

- Level: micro
- Design: `## Micro-design` выше
- Approved: — (при старте задачи)

## DoD

- [ ] AC1–AC3 выполнены.
- [ ] Решение записано.
