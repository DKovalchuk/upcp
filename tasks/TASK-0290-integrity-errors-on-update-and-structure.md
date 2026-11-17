# TASK-0290 — тот же 500 на IntegrityError: slug в `update()` и create component/module

**Spec:** `specs/SPEC-0036-race-hunting-contour.md` (находка при закрытии TASK-0227)
**Design:** требуется (standard) — при взятии задачи
**Status:** backlog
**Level:** standard
**Branch:** —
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

## Предложение

- Расширить guard из TASK-0227 на `update`-пути (rollback + доменный
  `Conflict`) и на component/module create.
- Контракт-тест «дубль на flush → 409» для каждого из пяти путей записи,
  чтобы новый сервис с `query → flush` не появился без guard.
- Проверка — те же T4-пробы на стенде (projects/features уже есть;
  component/module — добавить, если подтвердятся дефектом).

## Open questions

- Нужен ли общий помощник `conflict_from_integrity()` вместо копии блока
  в пяти местах — решить на design gate (в TASK-0227 копия оправдана:
  два места).
