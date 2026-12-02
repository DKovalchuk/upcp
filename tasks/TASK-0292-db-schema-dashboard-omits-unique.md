# TASK-0292 — `db-schema.md` не показывает уникальные ограничения

**Spec:** — (находка при TASK-0291)
**Design:** `## Micro-design` ниже
**Status:** done (2026-12-02)
**Level:** micro
**Branch:** `feature/SPEC-0036-race-contour-finish`
**Created:** 2026-11-18
**Source:** TASK-0291 — три slug-уникальности отсутствовали в моделях, и дашборд схемы этого не показывал

## Находка

`docs/contracts/db-schema.md` генерируется из `Base.metadata` и заявлен как
«authoritative» (`scripts/gen_contracts.py`), но выводит только колонки
(тип, nullable, PK), FK и индексы. Уникальных ограничений в дашборде нет
вообще: `grep uq_feature_project_slug docs/contracts/db-schema.md` пуст и до,
и после TASK-0291, как и `project.slug` с `unique=True`.

Следствие: ровно тот класс дрейфа, который чинил TASK-0291 (уникальность
есть в БД, нет в модели), в этом дашборде невидим — при этом он выглядит
полным описанием схемы.

## Micro-design

- Что: в генератор добавить строку `Unique: uq_feature_project_slug
  (project_id, slug), …` на таблицу — из `table.constraints` с
  `isinstance(c, UniqueConstraint)` плюс колонки с `column.unique`.
- Где: `scripts/gen_contracts.py` (рендер db-schema), регенерация
  `docs/contracts/db-schema.md`.
- Как проверить: `python scripts/gen_contracts.py --check` зелёный после
  регенерации; в файле есть все три `uq_*_slug` и `project.slug`;
  контрактный тест на наличие строки `Unique:` для `feature`.

## Open question — решён

Строкой `Unique:` под таблицей (а не колонкой в таблице): составное
ограничение с колонками читается одним взглядом, колонка в markdown-таблице
ломала бы выравнивание на длинных списках. Формат:

```text
Unique: `uq_feature_project_slug` (project_id, slug), `slug`
```

Анонимные одиночные (`column.unique`, он же анонимный `UniqueConstraint`) —
голым именем колонки; анонимные составные — списком `(user_id, org_id)`.

## Evidence (2026-12-02)

- `scripts/gen_contracts.py`: `_unique_parts()` + строка `Unique:` в
  `render_schema()`; порядок детерминирован (имена, затем колонки).
- `docs/contracts/db-schema.md`: +24 строки, 12 таблиц с уникальностями,
  включая три `uq_*_slug`, `project.slug`, `(user_id, org_id)`,
  `(user_id, role_id, org_id)`.
- Красные до реализации 3 теста → зелёные:
  `backend/tests/test_db_schema_contract.py` (3 passed).
- `python scripts/gen_contracts.py --check` → `contracts: OK (4 file(s))`.
- Регенерация остальных трёх контрактов не изменила ни байта — рендер
  детерминирован.

## Design gate

- Level: micro
- Approved: Dmitry 2026-12-02 — «Задача 0292 нуждается в подтверждении — я её
  подтверждаю.»
