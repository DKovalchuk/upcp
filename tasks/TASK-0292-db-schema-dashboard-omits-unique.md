# TASK-0292 — `db-schema.md` не показывает уникальные ограничения

**Spec:** — (находка при TASK-0291)
**Design:** `## Micro-design` ниже
**Status:** backlog
**Level:** micro
**Branch:** —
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

## Open question

Показывать ли составные уникальности отдельной секцией или колонкой
`Unique` в таблице — решить по читаемости (колонка проще, секция
информативнее для составных).
