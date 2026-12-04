# TASK-0343 — область structure в контуре: проба T4 «slug модуля»

**Spec:** SPEC-0036 (таксономия §1, оракул O4)
**Design:** `## Design` ниже (standard)
**Status:** done (2026-12-04)
**Level:** standard
**Branch:** `feature/SPEC-0036-TASK-0343-structure-t4`
**Created:** 2026-12-04
**Source:** «осталось по покрытию» — область `structure` без единой пробы

## Goal

Закрыть последнюю область без пробы: `structure` (компоненты/модули) — гонка
уникальности по slug модуля внутри компонента, судит O4.

## Current state

- Пробы покрывали `delivery`, `identity`, `quality`; `structure` — ноль, хотя
  `POST /components/{id}/modules` идёт через тот же `conflict_on_unique`, что и
  фиксированные ранее T4-классы.
- Уникальность объявлена в модели и миграции 0011:
  `uq_module_component_slug (component_id, slug)`.
- Сервис делает предварительный `SELECT` и полагается на индекс: проигравший
  в гонке получит `IntegrityError`, который обязан стать `409`, а не `500`.

## Design

Сценарий `structure_t4_modules`: проект → компонент (уникальные slug) →
`asyncio.Barrier(max(2, workers))` → N одновременных `POST` модуля с одним
slug. Оракул O4 (уже реализован): ровно один 2xx, остальные `409`; `5xx` —
находка. Гипотеза `structure-t4-module-slug`, класс T4, профиль nightly (по
критерию §6 smoke-промоушен не заявляем — находки нет).

## Acceptance Criteria

- [x] **AC1** Сценарий и гипотеза связаны контрактным тестом
      (`structure.yaml` + `structure_t4_modules.py`).
- [x] **AC2** Живая калибровка: honest-сборка `clean (0/5)`, мутант без
      `conflict_on_unique` — `probabilistic bug (6/10)` с `[500]`.
- [x] **AC3** Таксономия: T4 → проба, число проб 14, область `structure`
      закрыта.

## Design gate

- Level: standard (новая проба в существующей таксономии; продукт не меняется)
- Approved: Dmitry 2026-12-04 — «Давай добивать остатки» (выбран блок
  «Покрытие: quality/structure + 2–3 класса»)

## Evidence

- `python -m pytest tests/race tests/quality_gate -q -o pythonpath=.` —
  **195 passed** (194 базовых + 1 контрактный).
- Стенд `upcp-race-ci` (38085), 2026-12-04:
  - honest — `structure-t4-module-slug: clean (0/5) — O4: exactly one winner among 8`;
  - мутант (убрано `conflict_on_unique` из `ModuleService.create`, `docker cp` +
    restart) — `probabilistic bug (6/10) — O4: 2 server error(s) instead of a
    conflict ([500])`;
  - файл восстановлен, стенд снесён (`down -v`, каталоги `data/race-ci-*`
    удалены, порты 38085/35437/36387 свободны).

## Develop evidence (2026-12-04)

- Слито в develop батчем — MR **!201**, merge commit `241716f9`.
- develop-пайплайн **816**: `quality:gate` (7335) прогнал **10** smoke-проб —
  профиль выбирает пробы по классу, поэтому `structure-t4-module-slug`
  (класс T4) вошла в гейт автоматически: `clean (0/5) — O4: exactly one
  winner among 8`.
- `RCs: … race=0`, `quality gate exit: 0`.
