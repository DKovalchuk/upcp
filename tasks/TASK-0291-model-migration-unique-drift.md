# TASK-0291 — модели не объявляют три slug-уникальности, которые есть в БД

**Spec:** `specs/SPEC-0036-race-hunting-contour.md` (находка при закрытии TASK-0227)
**Design:** требуется (standard) — при взятии задачи
**Status:** backlog
**Level:** standard
**Branch:** —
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
  то, что БД запрещает.

## Goal

Модели описывают те же три уникальности, что и миграция, без новой
миграции (в БД индексы уже есть).

## Предложение

- `__table_args__ = (UniqueConstraint("project_id", "slug", name="uq_feature_project_slug"),)`
  и аналогично для component/module.
- Проверить, что `alembic check`/автоген не хочет создавать их повторно
  (имена совпадают с миграцией — ревизия должна остаться пустой).
- Тест: схема из моделей отвергает дубль (после этого T4-проба features
  может воспроизводить гонку и на SQLite).

## Риски

`create_all` в чужих тестах может начать падать на уже существующих
фикстурах с дублями — прогон полного бэкенд-сьюта обязателен.
