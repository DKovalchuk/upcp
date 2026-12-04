# TASK-0342 — область quality в контуре: проба T8 «complete против cancel»

**Spec:** SPEC-0036 (таксономия §1, оракулы §2)
**Design:** `## Design` ниже (standard)
**Status:** done (2026-12-04)
**Level:** standard
**Branch:** `feature/SPEC-0036-TASK-0342-quality-t8`
**Created:** 2026-12-04
**Source:** «осталось по покрытию» — область `quality` без единой пробы, класс T8 пуст

## Goal

Закрыть область `quality` и пустой класс T8 одной пробой: `POST
/tasks/{id}/complete` и `PATCH /tasks/{id}` (статус `cancelled`) одновременно —
принят должен быть ровно один переход, а строка читаться принятой.

## Current state

- В контуре 12 проб: области `delivery` и `identity`; `quality` — ноль.
- `TaskService.complete` (`backend/app/delivery/service.py:359`) пишет
  `task.status = "done"` напрямую: ни `validate_transition`, ни CAS из
  SPEC-0041 (`apply_status`), который стоит на `PATCH`/`move`.
- Класс T8 («порядок состояний») в таксономии есть, оракул O7 — нет.

## Design

**Инвариант (O7):** два перехода, нацеленных в **разные** статусы, не могут
оба получить 2xx; строка обязана читаться тем статусом, который был принят.
Оракул сравнивает намерение (сценарий кладёт `payload={"status": …}` в
write-наблюдение) с read-back — без таблиц и без догадок. Границы:

- меньше двух write-наблюдений, нет read-back, не-2xx read-back, непарсящийся
  payload, оба write в один и тот же статус → `env` (сломанная проба — не вердикт);
- оба 2xx → `bug`: «оба взаимоисключающих перехода приняты, строка читается X —
  признанный переход перезаписан»;
- ровно один 2xx, но строка читается другим статусом → `bug` (принятое не видно);
- ни одного 2xx → `clean` (сериализация сработала через отказ).

**Проба:** `quality-t8-complete-vs-cancel`, класс T8, оракул O7, профиль
nightly (smoke гейтит мержи — новую пробу туда не двигаем до критерия §6).
Сценарий: проект → фича → задача в `in_progress`; `asyncio.Barrier(2)`;
`complete` против `PATCH {"status":"cancelled"}`; read-back задачи.

**Пара переходов выбрана так, чтобы 2xx от обоих не мог быть легальной
последовательностью:** `complete` → `done` против `PATCH` →
`needs_clarification` (обе — рёбра строгого графа из `in_progress`, и ни одна
цель не достижима из другой). Вариант с отменой через `/move` отклонён: `/move`
идёт по человеческому графу и умеет возвращаться `done → backlog → … →
cancelled`, поэтому два 2xx там законны — проба была бы ложно-красной.

**Находка и фикс (2026-12-04, D2):** `TaskService.complete` писал
`status = "done"` напрямую — без `validate_transition` и без CAS, поэтому
оба перехода получали 2xx. Фикс в двух строках: `validate_transition(status,
"done")` → `422` при недостижимом ребре, затем `apply_status(..., "done",
path="complete")` → `409` при конкурентной смене; роутер `/complete` ловит
`InvalidTransition` (реэкспорт на публичной поверхности
`app.delivery.service`, чтобы не тянуть delivery-внутренности в quality-роутер).

## Acceptance Criteria

- [x] **AC1** O7 реализован и покрыт юнит-тестами (позитив, два 2xx, принятое
      не видно, оба отказа, три env-границы).
- [x] **AC2** Сценарий и гипотеза `quality-t8-complete-vs-cancel` связаны:
      контрактный тест падает, если класс/оракул/разметка пропадут.
- [x] **AC3** Живая калибровка на стенде: проба чувствительна — на старом
      коде `bug`, на фиксе `clean (0/5)`, повтор на мутанте снова `bug`.
- [x] **AC4** Таксономия и runbook обновлены: T8 → проба, O7 → реализован,
      число проб 13.
- [x] **AC5** Дефект закрыт: `complete` соблюдает граф переходов и CAS,
      покрыт швом в `backend/tests/test_task_state_cas.py`; полный бэкенд-сьют
      зелёный; контракт перегенерирован.

## Design gate

- Level: standard (новая проба в существующей таксономии; продукт не меняется)
- Approved: Dmitry 2026-12-04 — «Давай добивать остатки» (выбран блок
  «Покрытие: quality/structure + 2–3 класса»)

## Evidence

- `python -m pytest tests/race tests/quality_gate -q -o pythonpath=.` —
  **202 passed** (194 базовых + 7 O7 + 1 контрактный).
- **Живая калибровка (2026-12-04, стенд `upcp-race-ci`, порт 38085):**
  `quality-t8-complete-vs-cancel` — **bug (5/5)**:
  `O7: both exclusive targets were accepted (cancelled, done) and the row
  reads 'cancelled' — one acknowledged transition was overwritten`.
  Задача в `in_progress`; отмена идёт через `POST /tasks/{id}/move`
  (человеческий граф), завершение — `POST /tasks/{id}/complete`. Оба ответа
  2xx, строка остаётся в одном статусе: один клиент получил подтверждение
  перехода, которого в данных нет.
- Причина по коду: `TaskService.complete` (`backend/app/delivery/service.py:359`)
  пишет `task.status = "done"` напрямую — ни `validate_transition`, ни
  `apply_status` (CAS из SPEC-0041). `/move` CAS делает, `complete` — нет.
- Чувствительность (стенд, 2026-12-04): honest-сборка **до** фикса — `bug`
  (`both exclusive targets were accepted (done, needs_clarification)`); после
  фикса — `clean (0/5) — at most one transition landed
  (status=needs_clarification)`; мутант (старый `complete` через `docker cp` +
  restart) — снова `bug (6/10)`. Проба краснеет на сломанном коде и зеленеет на
  целом, без форы по времени и без пересборки образа.
- Промежуточная редакция пробы ходила в отмену через `/move` и давала
  `probabilistic bug` даже на фиксе: `/move` возвращается `done → backlog → …
  → cancelled`, то есть два 2xx — легальная последовательность. Отсюда
  окончательная пара `done` / `needs_clarification`.
- `backend/tests` после фикса — **1773 passed**; четыре теста и RBAC-матрица
  обновлены под контракт: `complete` больше не назначает статус из любого
  состояния.

## Develop evidence (2026-12-04)

- Слито в develop батчем — MR **!201**, merge commit `241716f9`.
- develop-пайплайн **816** (`c18f19b9`): `quality:gate` (7335) — `exit 0`,
  `RCs … race=0`; `backend:test` зелёный с новым контрактом `complete`
  (422 на недостижимом ребре, 409 при конкурентной смене).
- Проба `quality-t8-complete-vs-cancel` живёт в nightly (smoke не расширяем без
  критерия §6); в гейте 816 её нет по правилу класса.
