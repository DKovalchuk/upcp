# TASK-0291 — модели не объявляют три slug-уникальности, которые есть в БД

**Spec:** `specs/SPEC-0036-race-hunting-contour.md` (находка при закрытии TASK-0227)
**Design:** `## Design` ниже (standard)
**Status:** done — AC1–AC4 закрыты 2026-11-18
**Level:** standard
**Branch:** `feature/TASK-0291-model-unique-parity`
**Created:** 2026-11-17
**Source:** TASK-0227 — тест гонки на features не воспроизводит `IntegrityError` на герметичной схеме

## Находка

Миграция `0011_add_slug_unique_constraints.py` создаёт:

- `uq_component_project_slug` — `(project_id, slug)`;
- `uq_module_component_slug` — `(component_id, slug)`;
- `uq_feature_project_slug` — `(project_id, slug)`.

В моделях (`app/delivery/models.py`, `app/structure/models.py`) этих
ограничений нет: у `Feature`/`Component`/`Module` нет `__table_args__`
с `UniqueConstraint`. Следствия:

- герметичные тесты строят схему через `Base.metadata.create_all` —
  **без** этих индексов, поэтому гонка дублей там не воспроизводится
  (в TASK-0227 пришлось подменять `Session.flush`); реальный Postgres
  индекс имеет и отдаёт `IntegrityError`;
- расхождение модель↔миграция маскирует дрейф схемы: модель «разрешает»
  то, что БД запрещает; автогенерация следующей ревизии увидит эти
  ограничения как «лишние в БД» и попытается их пересоздать.

## Goal

Модели описывают те же три уникальности, что и миграция, без новой
миграции (в БД индексы уже есть).

## Non-goals

- Не менять состав и имена ограничений в БД.
- Не трогать `project.slug` — там паритет уже есть (`unique=True` в модели).
- Не добавлять ограничения, которых нет в БД (это была бы schema change).

## Design

**Current state.** `Base.metadata` знает про `feature`/`component`/`module`
всё, кроме трёх составных уникальностей; единственный источник правды о них —
файл миграции `0011`. `create_all` (герметичные тесты, `tests/`-конфикстуры)
строит схему без них, поэтому `IntegrityError` на дубле там не воспроизводится
в принципе.

**Target.**

1. `app/delivery/models.py` — `Feature.__table_args__ =
   (UniqueConstraint("project_id", "slug", name="uq_feature_project_slug"),)`.
2. `app/structure/models.py` — то же для `Component`
   (`uq_component_project_slug`) и `Module` (`uq_module_component_slug`).
3. Имена — **ровно** как в миграции: иначе автогенерация увидит «новое»
   ограничение рядом с существующим и следующая ревизия упадёт на дубле.
4. Новых миграций нет: БД уже содержит эти ограничения.

**Contract-тест паритета.** Единственный источник — файл миграции: тест
парсит `op.create_unique_constraint(<name>, <table>, [<cols>])` из `0011` и
сверяет с `Base.metadata` (имя, таблица, набор колонок). Дублировать список
в тесте нельзя — иначе дрейф снова станет возможен. Тест ловит оба
направления: «в миграции есть, в модели нет» и «в модели есть, в миграции нет»
(второе — для таблиц, которые миграция трогает).

**Поведенческий тест.** На схеме из моделей: дубль `(project_id, slug)` для
feature/component/module → `IntegrityError`; тот же slug в другом проекте
(компоненте) → вставка проходит. Второй тест важен: он доказывает, что
ограничение составное, а не глобальное.

**Decisions.**

- **D1.** Имена ограничений берём из миграции, не придумываем свои —
  автогенерация и `downgrade` остаются симметричными.
- **D2.** `__table_args__` в каждом классе (конвенция уже есть в
  `delivery/models.py`: `Task`, `TaskClaim`), не общий миксин — три класса,
  три разных ключа.
- **D3.** Тест паритета парсит миграцию, а не перечисляет имена (см. выше).
- **D4.** Проверка «автоген пуст» делается в CI
  (`backend:migrations` + паритет-тест), а не локальным `alembic check`:
  он требует живого Postgres, и локальный результат не был бы CI-доказательством.

**Alternatives.**

- *A. Оставить как есть, дублировать уникальность только в сервисах* —
  герметичные тесты продолжат врать про гонку, дрейф остаётся. Отклонено.
- *B. Новая миграция, создающая индексы «ещё раз»* — упадёт на существующих
  (или создаст дубли в проде). Отклонено.
- *C. Генерировать модели из БД (reflection)* — большая смена подхода ради
  трёх строк. Отклонено.

**Test matrix (AC ↔ test).**

| AC | Проверка |
|----|----------|
| AC1 | паритет-тест: три ограничения из `0011` присутствуют в `Base.metadata` с теми же именами/колонками |
| AC2 | поведение: дубль в том же родителе → `IntegrityError`; тот же slug в другом родителе → ok (feature/component/module) |
| AC3 | паритет-тест в обратную сторону: модели не объявляют slug-уникальностей, которых нет в миграции |
| AC4 | полный бэкенд-сьют зелёный; `backend:migrations` в CI зелёный |

**Risks.** Новая герметичная схема строже прежней: фикстуры, которые
тайно сеяли дубли `(project_id, slug)`, начнут падать — это и есть сигнал,
которого не хватало; такой тест надо чинить (уникальные slug'и), а не
ослаблять ограничение. Откат — удалить `__table_args__`, миграции не нужны.

**Observability.** Ничего не добавляется: изменение схемы в метаданных,
не в рантайме; поведение прод-БД не меняется.

## Acceptance criteria

- [x] **AC1** `Base.metadata` объявляет `uq_feature_project_slug`,
      `uq_component_project_slug`, `uq_module_component_slug` с теми же
      таблицами и колонками, что миграция 0011.
- [x] **AC2** На схеме из моделей дубль `(родитель, slug)` даёт
      `IntegrityError`, а тот же slug в другом родителе — вставляется.
- [x] **AC3** Обратная проверка: в моделях нет slug-уникальностей, которых
      нет в миграции (дрейф в обе стороны ловится).
- [x] **AC4** Полный бэкенд-сьют зелёный; `backend:migrations` в CI зелёный.

## Tests

| # | Test | Type | AC |
|---|------|------|----|
| T1 | `test_models_declare_migration_unique_constraints` | contract | AC1 |
| T2 | `test_models_declare_no_extra_unique_constraints` | contract | AC3 |
| T3 | `test_feature_slug_is_unique_per_project` | unit | AC2 |
| T4 | `test_component_and_module_slug_are_unique_per_parent` | unit | AC2 |

## As-built (2026-11-18)

- `app/delivery/models.py` — `Feature.__table_args__` с
  `uq_feature_project_slug`.
- `app/structure/models.py` — `Component.__table_args__` с
  `uq_component_project_slug`, `Module.__table_args__` с
  `uq_module_component_slug`; имена и колонки взяты из миграции 0011
  (решение D1), новых миграций нет.
- `backend/tests/test_schema_unique_parity.py` — 4 теста: паритет в обе
  стороны (парсинг `op.create_unique_constraint` из `0011`, без дублирования
  списка) и поведение на схеме из моделей, включая «тот же slug в другом
  родителе проходит» и «сессия жива после нарушения» (savepoint).
- Докстринг `test_slug_conflict_race.py` поправлен: сентинел `flush` в
  TASK-0227 остаётся не из-за отсутствующего индекса (его больше нет), а
  потому что однопоточный SQLite не даёт открыть окно TOCTOU.
- **Полный сьют: 1731 passed** — ни одна фикстура не сеяла дубли
  `(родитель, slug)`; риск из дизайна не реализовался.
- Замечание для TASK-0290: теперь поведение «дубль → `IntegrityError`»
  воспроизводится на герметичной схеме, поэтому guard'ы в сервисах можно
  тестировать без подмены `flush` (в TASK-0227 подмена была вынужденной).

## Design gate

- Level: standard
- Design: `## Design` выше
- Red evidence (2026-11-18, `pytest backend/tests/test_schema_unique_parity.py`):
  3 failed, 1 passed — `component.uq_component_project_slug`,
  `module.uq_module_component_slug`, `feature.uq_feature_project_slug`
  «enforced by the DB but not declared in the model»; оба поведенческих
  теста — `Failed: DID NOT RAISE IntegrityError` (герметичная схема дубль
  пропускает).
- Open questions: 0
- Approved: Dmitry 2026-11-18 — «Утверждаю»
