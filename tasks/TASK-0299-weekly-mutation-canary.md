# TASK-0299 — Недельная мутация-канарейка: контур доказывает, что не ослеп

**Spec:** `specs/SPEC-0039-contour-trust.md` (R9, AC9)
**Design:** `design/DESIGN-0039-contour-trust.md` (D10–D12); `## Design` ниже — as-built
**Status:** done (2026-12-04) — канарейка в develop, расписание id 2
**Level:** standard
**Branch:** `feature/SPEC-0036-race-contour-finish`
**Created:** 2026-12-02
**Source:** анализ зрелости контура (P1.4), `docs/drafts/race-contour-analysis-2026-12-02.md`

## Проблема

Чувствительность контура проверялась руками (TASK-0219 в 2026-11-16,
TASK-0298 в 2026-12-02): поднять стенд, подменить обработчик, прогнать
пробу, убедиться, что находка есть. Между калибровками никто не замечает,
если контур **ослеп**: сценарий перестал доходить до проверки, оракул
смотрит не туда, проба тихо стала `env`. Зелёная ночь и слепой контур
выглядят одинаково.

## Design

1. **Что канарейка делает** (внутри существующего джоба `race:hunt`, чтобы не
   поднимать второй стек):
   - на честной сборке гоняет `delivery-t1-project-persisted` и требует
     `clean` — проба не «залипла красной»;
   - подменяет `ProjectService.create` в контейнере на мутант «2xx без
     записи» (`docker compose cp` файла + restart), ждёт health, гоняет ту же
     пробу и требует `bug` — контур видит дефект.
2. **Мутант — патч по якорю, не копия файла.** `tests/race/canary.py`
   заменяет блок `with conflict_on_unique(...): flush; return` на
   `flush; delete; flush; return`. Если якорь исчез (рефакторинг
   `create`), команда завершается кодом 2 и внятным сообщением: обновить
   мутант — это работа, а не тишина.
3. **Расписание.** Отдельного джоба нет: `race:hunt` уже поднимает стек.
   Шаги канарейки выполняются только при `RACE_CANARY=1`, поэтому обычная
   ночь не меняется. Недельное расписание проекта ставится с этой
   переменной (Дмитрий/мейнтейнер, masked не нужен — не секрет).
4. **Провал канарейки — громкий.** Джоб выходит с кодом 1, печатает, какая
   половина не сработала, и (если есть креды) шлёт в Telegram
   «канарейка не сработала» — «другие значимые проблемы» по SPEC §14.
   Доставка best-effort, вердикт не меняет.
5. **Отчёты** обоих прогонов остаются в `tests/race/results/` (артефакт
   джоба), `canary.py verify` печатает однострочный итог для лога.

## Acceptance criteria

- [x] **AC1** `mutate` применяет мутант к копии `service.py`; без якоря —
      код 2 с сообщением (`test_the_mutation_replaces_the_guard_with_a_delete`,
      `test_a_moved_anchor_fails_loudly`).
- [x] **AC2** `verify`: `--expect clean` проходит только на чистом прогоне
      (`stuck red` иначе); `--expect bug` — только на `bug`
      (`probabilistic` не считается); отсутствие отчёта/пустой findings —
      код 2 (`test_verify_rejects_a_blind_contour`, `…weak_catch`,
      `…missing_report`, `…without_findings`).
- [x] **AC3** CI-контракт: шаги в `race:hunt` огорожены `RACE_CANARY=1`,
      порядок «честный → мутация → мутант», мутация после сбора app-логов
      (`test_the_weekly_canary_is_guarded_and_ordered`).
- [x] **AC4** Провал канарейки шлёт Telegram (best-effort) и красит джоб
      (`test_a_failed_canary_notifies_the_owner`); успешная — молчит
      (`test_a_green_canary_stays_silent`).
- [x] **AC5** Живой прогон на стенде `upcp-race`: `canary[clean]: honest build:
      probe is green` и `canary[bug]: mutant: probe is red (bug)`; стенд
      погашен.

## Evidence (2026-12-02, стенд `upcp-race` :38084)

| Половина | Команда | Итог |
|---|---|---|
| честная | `runner --only delivery-t1-project-persisted --report` + `canary.py verify … --expect clean` | `clean (0/5)`, `canary[clean]: honest build: probe is green` |
| мутант | `docker cp` → `canary.py mutate` → `cp` назад → `restart app` → прогон + `verify --expect bug` | `bug (5/5)`, `canary[bug]: mutant: probe is red (bug) — the contour still sees this class` |

- `tests/race` + `tests/quality_gate`: **176 passed**, ruff clean.
- Стенд снесён: контейнеры 0, `/tmp/upcp-race-*` 0, `.env.race` и
  `/tmp/canary-service.py` удалены; образ не менялся.
- Недельное расписание создано 2026-12-02: **id 2**, `17 4 * * 1`
  (Europe/Moscow), ref `develop`, переменная `RACE_CANARY=1`, active; next run
  2026-12-07T01:23Z. Ночное расписание (id 1) канарейку не запускает.

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: unit-тесты `test_canary.py` пишутся первыми (модуля нет)
- Open questions: 0
- Approved: Dmitry 2026-12-02 — «Оформи недельную мутация-канарейку.»

## Closure (2026-12-04)

Слито в develop (`130054a`, MR !183). Шаги канарейки в `race:hunt` огорожены
`RACE_CANARY=1`, поэтому обычные прогоны (в т.ч. 775) их не запускают;
недельное расписание живо — **id 2**, `17 4 * * 1`, next run 2026-12-07.
Локально `tests/quality_gate tests/race` — **180 passed** (в т.ч.
`test_canary.py`, 12 тестов).
