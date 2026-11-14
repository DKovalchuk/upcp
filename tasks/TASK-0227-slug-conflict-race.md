# TASK-0227 — `POST /projects` отдаёт 500 вместо 409 при гонке на slug

**Spec:** `specs/SPEC-0036-race-hunting-contour.md` (первая находка контура)
**Design:** `## Design` ниже (standard)
**Status:** design — ждёт approval на production-код
**Level:** standard
**Branch:** `feature/TASK-0227-slug-conflict-race`
**Created:** 2026-11-14
**Source:** прогон контура `20261114T064055Z-smoke` на dev-стенде (`develop`, :38083)

## Finding (evidence)

- 8 одновременных `POST /api/v1/projects` с одинаковым `slug` (барьер
  `asyncio.Barrier`, `tests/race/scenarios/delivery_t4.py`):
  **3 из 8 запросов → 500**, остальные 201/409.
- Повторяемость: **4 из 5** прогонов (`probabilistic bug`),
  `tests/race/results/20261114T064055Z-smoke/findings.json`:
  `O4: 3 server error(s) instead of a conflict ([500])`.
- Код: `ProjectService.create` (`backend/app/projects/service.py:29-39`) —
  `query → if existing: Conflict → add → flush`; `project.slug` объявлен
  `unique=True` (`backend/app/projects/models.py:15`), но `IntegrityError`
  в `backend/app` не обрабатывается нигде (grep пуст).
- Тот же паттерн у features: `FeatureService.create`
  (`backend/app/delivery/service.py:40-45`) — ожидаемо воспроизводится
  тем же сценарием с `slug`.

## Goal

Конкурентный дубль уникального ключа возвращает **409**, а не 500, и не
оставляет сессию в сломанном состоянии.

## Non-goals

- Не менять схему/уникальные индексы.
- Не вводить `Idempotency-Key` (отдельная задача, класс T5).
- Не менять поведение последовательного дубля (там уже 409 из pre-check).

## Design

**Current state.** `query → if existing → insert` — TOCTOU. Под
конкурентностью оба запроса проходят pre-check, второй `flush` падает
`IntegrityError`, FastAPI отдаёт 500. Сессия после `IntegrityError`
невалидна до `rollback()`.

**Target.** В точке записи ловить `IntegrityError` и превращать в
domain-`Conflict` (409) после `session.rollback()`:

- `ProjectService.create` и `FeatureService.create` — локальный `try/except
  IntegrityError` вокруг `flush`, `rollback()`, затем `raise Conflict(...)`;
- сообщение — то же, что у pre-check (`slug '…' already exists`), чтобы
  клиент не различал пути;
- pre-check оставить (дешёвый 409 без исключения в общем случае).

**Alternatives.**
- *A. Глобальный exception handler* `IntegrityError → 409` в `main.py`:
  проще, но теряет доменное сообщение и маскирует чужие нарушения
  целостности — отклонено.
- *B. `INSERT … ON CONFLICT DO NOTHING` + проверка `rowcount`*: Postgres —
  да, но SQLite-совместимость и текущий паттерн репозитория не готовы;
  отложено.
- *C. `SELECT … FOR UPDATE`*: не работает в SQLite, лишние блокировки —
  отклонено.

**Test matrix (AC ↔ test).**

| AC | Проверка |
|----|----------|
| AC1 | unit: `flush` бросает `IntegrityError` → API-путь отдаёт 409 (не 500) |
| AC2 | integration: T4-проба контура на стенде — `clean` (0 находок) |
| AC3 | integration: тот же сценарий для `POST /projects/{id}/features` |
| AC4 | сьют `projects`/`delivery` зелёный, сессия после 409 пригодна (следующий запрос 201) |

**Risks.** `rollback()` в сервисе может откатить и другие незакоммиченные
изменения в той же сессии — в хендлерах сессия на запрос, других записей
нет; зафиксировать тестом AC4.

## Acceptance criteria

- [ ] **AC1** При `IntegrityError` на `flush` эндпоинт возвращает 409 с
      доменным сообщением; 500 не наблюдается (unit-тест, red до фикса).
- [ ] **AC2** T4-проба контура на стенде — `clean` вместо
      `probabilistic bug` (до/после).
- [ ] **AC3** То же для features (slug) — сценарий и фикс.
- [ ] **AC4** Бэкенд-сьют зелёный; после 409 сессия пригодна (следующий
      create — 201).

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_project_slug_conflict_returns_409_on_integrity_error` | unit | AC1 |
| T2 | `test_feature_slug_conflict_returns_409_on_integrity_error` | unit | AC3 |
| T3 | `tests/race` T4 на стенде | integration | AC2 |
| T4 | `test_create_after_conflict_succeeds` | unit | AC4 |

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: ожидается — unit-тест T1 красный до фикса; живое
  доказательство гонки уже есть (`20261114T064055Z-smoke`)
- Open questions: 0
- Approved: — (ожидается)
