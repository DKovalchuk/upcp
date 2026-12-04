# TASK-0298 — Оракул персистентности O6: 2xx без записи ловится follow-up GET

**Spec:** `specs/SPEC-0039-contour-trust.md` (R8, AC8)
**Design:** `design/DESIGN-0039-contour-trust.md` (D8–D9); `## Design` ниже — as-built
**Status:** done (2026-12-04) — O6 в develop, проба в smoke
**Level:** standard
**Branch:** `feature/SPEC-0036-race-contour-finish`
**Created:** 2026-12-02
**Source:** анализ зрелости контура (P1.3), `docs/drafts/race-contour-analysis-2026-12-02.md`

## Проблема

Класс «ответ 2xx, записи нет» ловится только руками: T6-находка (TASK-0293)
выяснилась запросом в Postgres (`task_claim` = 0 строк), сам контур этого не
видел — оракул O5 считал «8 победителей» по кодам ответов. Чёрно-ящичная
проверка должна быть в контуре: после успешной записи — прочитать объект по
id и убедиться, что он там.

## Design

1. **`Observation.check`** (`contract.py`, поле с дефолтом `""`): сценарий
   помечает наблюдения `"write"` (то, что создаёт) и `"readback"` (то, что
   проверяет). Без меток O6 не гадает.
2. **Оракул O6** (`oracles.py`, в `ORACLES`):
   - есть запись с не-2xx → нарушение («create answered N»): в этой пробе
     slug уникален, конфликт невозможен, значит запись не состоялась;
   - нет размеченной записи или нет readback → `env` (проба не сделала свою
     работу), не находка;
   - readback не 2xx → нарушение: «N записей ответили 2xx, но GET … ответил
     404 — успех не сохранён»;
   - все readback 2xx → `ok`.
3. **Гипотеза `delivery-t1-project-persisted`** (`hypotheses/delivery.yaml`):
   T1, `O6`, 8 воркеров за барьером, уникальный slug на воркера: создать
   проект → сразу прочитать по id. Класс T1 входит в smoke, поэтому проба
   работает и в гейте мержей.
4. **Сценарий `delivery_t1_project_persisted.py`**: один логин на прогон
   (общий токен), барьер, по одной паре `write`/`readback` на воркера;
   тело ответа readback кладётся в `detail`, чтобы находка сразу говорила,
   что именно ответил сервер.

## Non-goals

- Не проверять чтение списком/поиском (достаточно GET по id).
- Не заменять O1 (видимость дочернего ресурса) — O6 про сам объект.
- Не менять другие оракулы.

## Acceptance criteria

- [x] **AC1** `O6` на подставных наблюдениях: 2xx+2xx → ok; 2xx+404 → красный
      с «not persisted»; не-2xx запись → красный; без readback/меток → `env`
      (`tests/race/test_oracles.py`, 5 тестов O6).
- [x] **AC2** Гипотеза объявлена, включена, оракул O6, сценарий существует и
      размечает `write`/`readback`; класс T1 → проба входит и в smoke гейта
      (`test_the_persistence_probe_is_wired_end_to_end`).
- [x] **AC3** Живой прогон на стенде `upcp-race`: clean 0/5 на честной сборке
      и **bug 5/5** на мутанте «2xx без записи»; стенд погашен.

## Evidence (2026-12-02, стенд `upcp-race` :38084)

| Прогон | Итог |
|---|---|
| честная сборка | `clean (0/5) — O6: every 2xx write is readable (8/8)` |
| мутант `ProjectService.create` (flush + delete, ответ 2xx) через `docker cp` + restart | `bug (5/5) — O6: 8 write(s) answered 2xx, but GET /api/v1/projects/<id> answered 404 — success was not persisted` |

- Полный `tests/race` + `tests/quality_gate`: **163 passed**, ruff clean.
- Стенд снесён в том же заходе: контейнеров `upcp-race` — 0, каталогов
  `/tmp/upcp-race-*` — 0, мутантный файл и `.env.race` удалены; образ не
  менялся (`docker cp` правил только контейнер).

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence: тесты O6 пишутся первыми (оракула нет — красные)
- Open questions: 0
- Approved: Dmitry 2026-12-02 — «Оракул follow-up GET после 2xx — давай.»

## Closure (2026-12-04)

Слито в develop (`130054a`, MR !183). Develop-пайплайн **775** (`9d728db`):
`delivery-t1-project-persisted: clean (0/5) — O6: every 2xx write is readable
(8/8)`; `race=0`. Локально `tests/quality_gate tests/race` — **180 passed**
(в т.ч. 5 тестов O6 в `test_oracles.py`).
