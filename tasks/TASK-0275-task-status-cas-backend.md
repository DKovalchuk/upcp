# TASK-0275 — CAS статуса задачи: бэкенд `update`/`move`/`claim`

**Spec:** `specs/SPEC-0041-task-state-cas.md` (R1–R5)
**Design:** `design/DESIGN-0041-task-state-cas.md` (D1–D7)
**Status:** ready (approved via SPEC-0041)
**Level:** feature (часть SPEC-0041)
**Branch:** `feature/SPEC-0041-task-state-cas`
**Created:** 2026-12-04
**Source:** находка контура T3 (`bug 5/5`, fingerprint `1cb1f6731903be6f`, TASK-0274)

## Goal

Статус задачи пишется только условно: `UPDATE … WHERE id=:id AND status=:expected`.
Проигравший получает `409` и не оставляет следов; инвариант «активный claim ⟺
`claimed`» держится под конкуренцией.

## Scope

| Файл | Что |
|---|---|
| `backend/app/delivery/lifecycle.py` | `apply_status(session, task, target, *, expected=None)` → `Conflict` при `rowcount == 0` |
| `backend/app/delivery/service.py` | `update`/`move` идут через `apply_status`; события — после успеха |
| `backend/app/delivery/workflow.py` | `claim`: CAS до `add(TaskClaim)` |
| `backend/app/api/v1/delivery.py` | `409` в `responses` у `PATCH` и `move` |
| `backend/app/delivery/metrics_sampler.py` | `upcp_task_status_conflicts_total{path}` |
| `backend/tests/test_task_state_cas.py` | T1–T6 из DESIGN §4 |

## Acceptance criteria

- [ ] **AC1** Устаревшая запись статуса в любой из трёх путей даёт `409` с
      `detail` «task state changed: expected '…'»; успешные пути не меняются.
- [ ] **AC2** Событие публикуется только победителем; проигравший `claim` не
      создаёт строку заявки и не оставляет активной заявки.
- [ ] **AC3** `PATCH` без статуса (другие поля) работает как раньше — T2-проба
      остаётся зелёной.
- [ ] **AC4** Метрика конфликтов и лог `event=task_state_conflict` (без
      секретов и внутренних id в `detail`).
- [ ] **AC5** `backend/tests` зелёные; проба `delivery-t3-claim-vs-cancel` на
      стенде — `clean 0/5`.

## Tests (red first)

| # | Test | Type |
|---|---|---|
| T1 | `test_stale_status_write_is_a_conflict` (две сессии) | integration |
| T2 | `test_apply_status_writes_nothing_on_conflict` | unit |
| T3 | `test_patch_with_stale_status_is_409` | api |
| T4 | `test_move_from_a_stale_status_is_409` | api |
| T5 | `test_claim_loser_leaves_no_active_claim` | api |
| T6 | `test_conflict_increments_the_metric` | unit |

## Evidence (ожидается)

- Красные тесты до `apply_status`.
- `python -m pytest backend/tests` — полный набор; `tests/race` + `tests/quality_gate`.
- Стенд `upcp-race`: проба T3 `clean 0/5`; мутант «CAS заменён безусловной
  записью» → `bug` (проверка, что зелёный — не слепота). Стенд снести.

## Design gate

- Level: feature (наследует approval SPEC-0041)
- Design: DESIGN-0041 §1–§3
- Open questions: 0
- Approved: унаследован из SPEC-0041 — Dmitry 2026-12-04 «Утверждаю SPEC-0041»
