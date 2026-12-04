# TASK-0294 — Claim-гонка отдаёт 500 вместо 409 (`uq_task_claim_active` не обработан)

**Spec:** `specs/SPEC-0036-race-hunting-contour.md` (находка контура)
**Design:** `## Micro-design` ниже
**Status:** done (2026-12-02)
**Level:** micro
**Branch:** `feature/SPEC-0036-race-contour-finish`
**Created:** 2026-12-02
**Source:** T6 (`delivery-t6-task-claim`), прогон на стенде `upcp-race` после TASK-0293

## Находка

Барьер из 8 разных агентов на одну `ready`-задачу: `O5: 4 server error(s)
instead of a conflict ([500])`, 4/5 повторов. В логе app —
`UniqueViolation: duplicate key value violates unique constraint` на вставке
`task_claim`.

`WorkflowService.claim` (`backend/app/delivery/workflow.py`) делает
check-then-insert: читает активный claim, затем вставляет. Частичный
уникальный индекс `uq_task_claim_active` ловит проигравшего, но
`IntegrityError` никуда не маппится → 500. Это тот же класс, что TASK-0227
починил для slug-гонки: защита в БД есть, HTTP-контракт — 409 — не отдаётся.

## Micro-design

- Что: вставку claim обернуть в `conflict_on_unique(session, "task is already
  claimed")` (`app/shared/integrity.py`), как это сделано в
  `ProjectService.create` / `FeatureService.create`.
- Где: `backend/app/delivery/workflow.py::WorkflowService.claim`; helper
  `_active_claim` для читаемости и тестируемости.
- Как проверить: unit-тест с подменённым `_active_claim` (симуляция
  interleaving: строка уже вставлена, проверка её «не видит») → `Conflict`,
  не `IntegrityError`; живой прогон T6 → 201 + 409, вердикт clean.

## Acceptance criteria

- [x] **AC1** `claim` на задаче с уже активным claim другого агента
      (проверка «не видит» его — гонка) отвечает `Conflict` → 409.
      Тест `test_claim_lost_to_the_unique_index_is_a_conflict`: красный без
      обёртки (`git stash` → FAILED), зелёный с ней.
- [x] **AC2** T6 на стенде: `clean (0/5) — O5: exactly one winner among 8`;
      полный nightly 5/5 clean, smoke 4/4 clean.

## Evidence (2026-12-02)

- `WorkflowService._active_claim()` + `conflict_on_unique(...)` вокруг
  `flush()` в `claim` (`backend/app/delivery/workflow.py`).
- `backend/tests/test_workflow.py`: 17 passed; полный backend — 1758 passed.
- Живой прогон после пересборки образа: `delivery-t6-task-claim: clean (0/5)`.

## Design gate

- Level: micro
- Design: `## Micro-design` выше
- Red evidence: unit-тест на `IntegrityError` → `Conflict` пишется первым
- Open questions: 0
- Approved: Dmitry 2026-12-02 — «Починить сейчас (TASK-0294)»
