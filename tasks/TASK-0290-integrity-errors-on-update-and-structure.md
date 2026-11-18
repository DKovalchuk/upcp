# TASK-0290 — тот же 500 на IntegrityError: slug в `update()` и create component/module

**Spec:** `specs/SPEC-0036-race-hunting-contour.md` (находка при закрытии TASK-0227)
**Design:** `## Design` ниже (standard)
**Status:** done — AC1–AC5 закрыты 2026-11-18
**Level:** standard
**Branch:** `feature/TASK-0290-integrity-guard`
**Created:** 2026-11-17
**Source:** TASK-0227 — гонка на slug даёт 500 вместо 409

## Находка

TASK-0227 закрывает **только** `create` у projects и features. Тот же
класс остаётся открытым:

1. **`update` с новым slug** — `ProjectService.update` (`app/projects/service.py`)
   делает pre-check «есть ли такой slug у другого проекта» и `flush`;
   при гонке двух `PATCH` на один slug второй падает `IntegrityError` → 500.
   `FeatureService.update` (`app/delivery/service.py`) в отличие от create
   валидирует `fields` без проверки slug вовсе — то есть пишет любой slug
   и полагается только на индекс.
2. **`create` у component/module** — `uq_component_project_slug` и
   `uq_module_component_slug` объявлены миграцией 0011; сервисы
   (`app/structure/service.py`) дублируют паттерн `query → add → flush`,
   значит гонка воспроизводит те же 500.

## Goal

Ни один пишущий эндпоинт не отдаёт 500 на дубле уникального ключа.

## Non-goals

- Не менять формат ошибок и схемы запросов.
- Не вводить `Idempotency-Key`.
- Не менять поведение последовательного дубля, где pre-check уже даёт 409.

## Design

**Current state (проверено по коду 2026-11-18).**

| Сервис | create | update |
|---|---|---|
| `ProjectService` | guard из TASK-0227 | pre-check по slug + `flush`, **без** guard |
| `FeatureService` | guard из TASK-0227 | **нет pre-check по slug**, `setattr` + `flush` |
| `ComponentService` | pre-check + `flush`, без guard | pre-check + `flush`, без guard |
| `ModuleService` | pre-check + `flush`, без guard | pre-check + `flush`, без guard |

Итого шесть точек записи без guard и одна (features update), где дубль даёт
500 даже без гонки — просто потому, что slug там не проверяется вообще.

**Target.**

1. **Один предикат вместо копий.** `app/shared/integrity.py` — контекстный
   менеджер `conflict_on_unique(session, message)`: внутри `try: yield`,
   на `IntegrityError` — `session.rollback()`, и если текст драйвера про
   unique — `raise Conflict(message) from exc`, иначе `raise`. Блоки
   TASK-0227 в `projects/service.py` и `delivery/service.py` переводятся на
   него (поведение то же, предикат один).
2. **Guard во всех точках записи**, которые могут попасть в slug-индекс:
   `ProjectService.create/update`, `FeatureService.create/update`,
   `ComponentService.create/update`, `ModuleService.create/update`.
3. **`FeatureService.update` получает pre-check по slug** — как у
   `ComponentService.update`: тот же родитель (`project_id`), исключая
   самого себя, сообщение как у `FeatureService.create`
   (`slug '<s>' already exists in project`). Без этого последовательный
   дубль зависит от текста ошибки драйвера, а сообщения create и update
   расходятся.
4. **Только unique → 409.** FK/CHECK пробрасывается (негативный тест из
   TASK-0227 остаётся, добавляется такой же для update).

**Почему helper, а не ещё шесть копий.** Восемь точек записи делят один
предикат («это дубль уникального ключа?»); копии разъедутся на первой же
правке текста драйвера, а цена ошибки — либо 500 вместо 409, либо 409 на
FK-нарушении. У абстракции восемь вызывающих — это не спекуляция.

**Alternatives.**

- *A. Копировать блок TASK-0227 в каждое место* — 6×7 строк, предикат
  дублируется, расхождение молчаливое. Отклонено.
- *B. Глобальный handler `IntegrityError → 409`* — отклонён ещё в
  TASK-0227: теряет доменное сообщение, маскирует FK/CHECK.
- *C. `INSERT … ON CONFLICT DO NOTHING/UPDATE`* — меняет семантику (дубль
  перестаёт быть конфликтом), Postgres-специфично. Отклонено.
- *D. Только pre-check без guard* — это ровно TOCTOU, который чиним.

**Test matrix (AC ↔ test).**

| AC | Проверка |
|----|----------|
| AC1 | параметризованный тест: 8 путей (4 ресурса × create/update), `IntegrityError` на flush → 409, не 500 |
| AC2 | сообщение guard'а = сообщению pre-check для каждого ресурса; features update проверяет slug |
| AC3 | негативный: FK-нарушение остаётся 500 (create и update) |
| AC4 | живая T4-проба на update: два `PATCH` одного slug за барьером → ровно один 200, остальные 409 |
| AC5 | полный бэкенд-сьют зелёный; после 409 сессия пригодна |

**Проверка самого helper'а.** `conflict_on_unique` тестируется напрямую:
unique → `Conflict` + `rollback` вызван; FK → пробрасывается, `Conflict`
не подменяет; без исключения — прозрачно.

**Live probe (AC4).** `tests/race/scenarios/delivery_t4_update.py`: создаются
два проекта, затем за `asyncio.Barrier` оба получают `PATCH` на один slug;
оракул O4 (ровно один 2xx, остальные 409). Гипотеза
`delivery-t4-project-slug-update` в `hypotheses/delivery.yaml`, профиль
nightly. Component/module живой пробы не получают: их сервисы — копия
projects, guard покрыт параметризованным тестом; отдельная проба
добавляется, если дефект подтвердится.

**Risks.** `rollback()` в update-пути откатывает и другие незакоммиченные
изменения той же сессии — в хендлерах сессия на запрос, других записей нет
(проверено в TASK-0227); закрепляется тестом «сессия пригодна после 409».

**Rollback.** Изменение локальное в сервисах; откат — снять guard'ы и
pre-check в features update; helper можно оставить неиспользуемым или
удалить. Миграций нет.

**Observability.** Новых метрик нет: 409 и 500 уже различимы по коду
ответа, событие штатное. Если понадобится лог — отдельное решение.

## Acceptance criteria

- [x] **AC1** Дубль slug на любом пишущем пути (projects/features/components/
      modules × create/update) даёт 409, а не 500 — включая гонку
      (`IntegrityError` на `flush`).
- [x] **AC2** Сообщение guard'а совпадает с сообщением pre-check того же
      ресурса; `FeatureService.update` проверяет slug так же, как create.
- [x] **AC3** Не-unique `IntegrityError` (FK/CHECK) по-прежнему 500 —
      guard не маскирует чужие нарушения.
- [x] **AC4** T4-проба на update (`delivery-t4-project-slug-update`) —
      `clean` на стенде: ровно один 200, остальные 409.
- [x] **AC5** Полный бэкенд-сьют зелёный; сессия пригодна после 409.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_conflict_on_unique_maps_only_unique_violations` | unit | AC3 |
| T2 | `test_duplicate_slug_on_create_is_409[...]` (4 ресурса) | unit | AC1 |
| T3 | `test_duplicate_slug_on_update_is_409[...]` (4 ресурса) | unit | AC1 |
| T4 | `test_feature_update_duplicate_slug_is_409_without_a_db_error` | unit | AC2 |
| T5 | `test_conflict_message_matches_the_pre_check[...]` | unit | AC2 |
| T6 | `tests/race` `delivery-t4-project-slug-update` на стенде | integration | AC4 |
| T7 | полный бэкенд-сьют | CI | AC5 |

## As-built (2026-11-18)

- `app/shared/integrity.py` — `conflict_on_unique(session, message)`:
  `rollback()` + `Conflict` только когда текст драйвера содержит «unique»
  (SQLite `UNIQUE constraint failed`, Postgres `duplicate key value violates
  unique constraint`), иначе исключение пробрасывается.
- Guard стоит на всех восьми точках записи: `ProjectService.create/update`,
  `FeatureService.create/update`, `ComponentService.create/update`,
  `ModuleService.create/update`. Блоки TASK-0227 переведены на helper
  (поведение то же, предикат один).
- `FeatureService.update` получил pre-check по slug (родитель `project_id`,
  исключая себя) — до этого переименование на slug соседа давало 500 без
  всякой гонки.
- `tests/race/scenarios/delivery_t4_update.py` + гипотеза
  `delivery-t4-project-slug-update` (класс T4 → попадает и в smoke-набор
  гейта, и в ночной профиль).

## Evidence (2026-11-18)

| AC | Доказательство |
|----|----------------|
| AC1 | red 9 failed / 5 passed (`assert 500 == 409` на create component/module и update всех четырёх) → green: 14 тестов `test_duplicate_slug_write_paths.py`. |
| AC2 | `test_conflict_message_matches_the_pre_check[4 ресурса]` — тела 409 совпадают байт в байт; `test_feature_update_duplicate_slug_is_409_without_a_db_error` — последовательный дубль без ошибки драйвера. |
| AC3 | `test_foreign_key_violation_is_not_masked_as_a_conflict` → 500; 5 юнит-тестов helper'а (`test_conflict_on_unique.py`), включая постгресовый текст. |
| AC4 | стенд `upcp-race` из этой ветки: до фикса (файл projects из `origin/develop` через `docker cp`) — `delivery-t4-project-slug-update: probabilistic bug (3/5) — O4: 3 server error(s) ([500])`; после — `clean (0/5) — exactly one winner among 8`. |
| AC5 | полный бэкенд-сьют **1750 passed**; сессия пригодна после 409 — `test_create_after_conflict_succeeds` (TASK-0227) остаётся зелёным. |

Стенд погашен в том же заходе: 0 контейнеров `upcp-race`, 0 каталогов
`/tmp/upcp-race-*`, образ и `.env.race` удалены.

## Follow-ups

- Component/module живой пробы не получили: сервисы — копия projects, guard
  покрыт параметризованным тестом. Проба добавляется, если дефект всплывёт.

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence (2026-11-18, `pytest backend/tests/test_duplicate_slug_write_paths.py`):
  9 failed, 5 passed — `assert 500 == 409` на create component/module и на
  update всех четырёх ресурсов; `test_feature_update_duplicate_slug_is_409_without_a_db_error`
  — 500 без всякой гонки; сообщения guard'а для component/module отсутствуют.
  Зелёными (как и ожидалось) остались create project/feature (guard из
  TASK-0227), негативный FK-тест и два уже существующих 409 pre-check.
- Open questions: 0
- Approved: Dmitry 2026-11-18 — «Утверждаю»
