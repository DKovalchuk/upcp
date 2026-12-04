# TASK-0274 — T3: write skew «claim vs cancel» и оракул O3

**Spec:** `specs/SPEC-0036-race-hunting-contour.md` (таксономия: класс T3, оракул O3)
**Design:** `## Design` ниже (standard, в рамках SPEC-0036 — как T5 §16 и T2)
**Status:** done (2026-12-04) — проба нашла настоящий write skew (5/5)
**Level:** standard
**Branch:** `feature/TASK-0274-t3-write-skew`
**Created:** 2026-12-04
**Source:** `docs/drafts/race-contour-analysis-2026-12-02.md` P2.6; `docs/ops/race-taxonomy.md` — T3/O3 без пробы

## Проблема

Класс T3 («write skew») в таксономии объявлен, но пробы и оракула нет.
Классический write skew: две операции по отдельности законны, вместе нарушают
инвариант, потому что ни одна не проверяет то, что читает другая.

В UPCP есть готовый инвариант такого рода: **активный claim ⟺ статус
`claimed`**. Задача в `ready` допускает два взаимоисключающих перехода:

- агент забирает её (`claim`: `ready → claimed` + строка `TaskClaim(state=active)`);
- задачу отменяют (`PATCH status=cancelled`: `ready → cancelled` — переход
  разрешён `VALID_TRANSITIONS`).

Оба пути сначала **читают** `task.status`, проверяют его и только потом пишут;
условной записи по статусу нет. Если оба прочитают `ready` и оба закоммитят,
получится `cancelled` + активный claim: агент держит заявку на отменённую
задачу, `release` ему уже нечем оправдать.

## Как устроено сейчас (карта)

| Путь | Что делает | Где |
|---|---|---|
| `PATCH /api/v1/tasks/{id}` | `get` → `validate_transition(t.status, new)` → `setattr` → `flush` | `TaskService.update`, `delivery/service.py` |
| `POST /api/v1/tasks/{id}/move` | `get` → `find_path(t.status, target)` → `t.status = target` → `flush` | `TaskService.move` |
| `POST /api/v1/tasks/{id}/claim` | `get` → `task.status != "ready" → 409` → активный claim есть → 409 → `add(claim)` + `status="claimed"` → `flush` под `conflict_on_unique` | `TaskWorkflow.claim`, `delivery/workflow.py` |

Защита от гонки сегодня есть только у строки claim (частичный уникальный индекс
`uq_task_claim_active`); сам `status` пишется безусловно, поэтому
`READ COMMITTED` + два разных намерения дают именно write skew, а не 409.

Наблюдаемость чёрным ящиком уже есть: `GET /api/v1/tasks/{id}/claims` отдаёт
`state` каждой заявки, `GET /api/v1/tasks/{id}` — статус.

## Design

### D1. Провокация

Задача в `ready` (создаётся сетапом: проект → фича → задача через API).
Барьер на двух клиентов:

- **A** — `POST /tasks/{id}/claim` токеном агента;
- **B** — `PATCH /tasks/{id}` `{"status": "cancelled"}`.

После барьера read-back: `GET /tasks/{id}` и `GET /tasks/{id}/claims`.

### D2. Оракул O3 — инвариант, а не коды

`Observation.payload` (введён в TASK-0273) несёт JSON: `write` — что отправили
(`{"status": "cancelled"}` / `{"claim": true}`), `readback` — что вернули
`GET task` и `GET claims`. O3 судит инвариант:

| Условие | Вердикт |
|---|---|
| нет `write`-наблюдений | `env` |
| два разных принятых (`2xx`) целевых статуса | нарушение: взаимоисключающие переходы оба приняты |
| `status == cancelled` и есть claim со `state == active` | нарушение: активная заявка на отменённой задаче |
| `status == claimed` и активных заявок ≠ 1 | нарушение: статус и заявки расходятся |
| нет read-back или payload не разбирается | `env` |
| иначе | `ok` |

`env` приоритетнее нарушения: сломанная проба не должна выглядеть дефектом.

### D3. Гипотеза и профиль

`delivery-t3-claim-vs-cancel`, `class: T3`, `oracle: O3`, `profile: nightly`,
`SEVERITY["T3"] = "high"` (потерянное состояние задачи + висящая заявка).
В smoke не идёт: сначала находка, потом решение о гейте.

### D4. Калибровка

Честная сборка — ожидаем либо `clean`, либо находку (см. D5): прогон покажет,
воспроизводится ли окно на стенде. Если находка есть, чувствительность
доказана ею; если нет — мутант: `claim` пишет статус без проверки
`task.status == "ready"` (снимаем чтение-проверку), тогда оба пути проходят
всегда.

### D5. Если находка подтвердится — фикс отдельной задачей

Правка «условная запись по статусу» (`UPDATE task SET status=:new WHERE id=:id
AND status=:old`, `rowcount == 0 → 409`) меняет публичный контракт `PATCH`
(появляется 409) и трогает оба пути (`update`, `move`, `claim`). Это
**feature-уровень**: отдельная задача со своим дизайном и approval, а не
побочная правка внутри пробы. Проба остаётся красной в nightly до фикса — это
и есть сигнал.

### D6. Границы

- Не трогаем `heartbeat`/`release` этой задачей (их инварианты — `claimed` уже
  установлен; отдельная проба, если понадобится).
- Не меняем `HUMAN_TRANSITIONS`: отмена из `ready` — легитимное действие
  человека, а не дефект графа.

## Acceptance criteria

- [x] **AC1** O3 на подставных наблюдениях: `cancelled` + активный claim →
      красный; два принятых разных статуса → красный; `claimed` без заявки →
      красный; нет read-back → `env`.
- [x] **AC2** Гипотеза объявлена (`class: T3`, `oracle: O3`), сценарий
      существует и размечает `write`/`readback`, контракт-тест зелёный.
- [x] **AC3** Живой прогон на стенде `upcp-race`: вердикт записан как есть
      (`clean` или находка с долей), при `clean` — мутант D4 даёт `bug`;
      стенд погашен.
- [x] **AC4** Таксономия: T3 → имя пробы, O3 → «реализован», покрытие
      обновлено; `SEVERITY["T3"]`; `PROJECT_STATUS.md`.
- [x] **AC5** `tests/race` + `tests/quality_gate` зелёные; `quality:gate`
      не меняется.

## Evidence (2026-12-04, стенд `upcp-race` :38084)

| Прогон | Итог |
|---|---|
| честная сборка | `bug (5/5) — O3: the task is cancelled, but 1 claim(s) stay active — write skew` |
| находка | fingerprint `1cb1f6731903be6f`, класс T3, severity high, `5/5` |

Мутант D4 не понадобился: дефект воспроизводится на честной сборке в каждом
повторе, то есть проба чувствительна по факту находки.

- Red evidence: `ImportError: cannot import name
  'o3_mutually_exclusive_transitions'` до реализации оракула.
- `tests/race` + `tests/quality_gate`: **194 passed** (было 187, +7).
- Стенд снесён: контейнеров `upcp-race` — 0, `/tmp/upcp-race-*` — 0,
  `.env.race` удалён.
- Уведомление владельцу в этом прогоне не отправлялось: канал требует
  внешней отправки, а она в этом ходе не запрашивалась (политика). В CI путь
  штатный (`--notify-run` после сбора app-логов).

## Фикс

По D5 — отдельная feature-задача: условная запись `UPDATE … WHERE status =
:old` с `rowcount == 0 → 409` меняет публичный контракт `PATCH` и трогает
`update`, `move`, `claim`. Проба остаётся красной в nightly до фикса — это
сигнал, а не регрессия контура.

## Tests (red first)

| # | Test | Type | AC |
|---|---|---|---|
| T1 | `test_o3_rejects_an_active_claim_on_a_cancelled_task` | unit | AC1 |
| T2 | `test_o3_rejects_two_accepted_exclusive_targets` | unit | AC1 |
| T3 | `test_o3_rejects_a_claimed_task_without_a_claim` | unit | AC1 |
| T4 | `test_o3_without_readback_is_environment` | unit | AC1 |
| T5 | `test_the_write_skew_probe_is_wired_end_to_end` | contract | AC2 |

## Design gate

- Level: standard (в рамках SPEC-0036; прецеденты — TASK-0272/T5, TASK-0273/T2)
- Design: этот раздел
- Red evidence: тесты O3 пишутся первыми (оракула нет)
- Open questions: 0
- Approved: Dmitry 2026-12-04 — «Утверждаю дизайн TASK-0274»
