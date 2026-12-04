# TASK-0340 — контур: обещанное хранение артефактов и критерий промоушена

**Spec:** SPEC-0036 (§9 Practices)
**Design:** `## Design` ниже (micro, два пункта)
**Status:** done (2026-12-04)
**Level:** micro
**Branch:** `feature/SPEC-0036-contour-retention`
**Created:** 2026-12-04
**Source:** `race-contour-maturity-gaps` — «осталось по эксплуатации»

## Goal

Закрыть два обещания контура, которые были только текстом: 30-дневное
хранение артефактов прогонов (SPEC-0036 §9) и количественный критерий
промоушена пробы в smoke (дыра, найденная после TASK-0273/0274).

## Non-goals

- Реестр истории между прогонами, метрики контура, параллельные гипотезы —
  отдельное решение (нужна durable-точка хранения и выбор pushgateway).
- Новые классы T7–T15 и области `quality`/`structure` — покрытие, не
  эксплуатация.
- TASK-0304 (`lane.py` не покрывает `backend/**`) — другой механизм.

## Current state

- `maintenance:cleanup` чистит docker-теги, образы, тома кеша; про
  `tests/race/results/` не знает, хотя каталог gitignored и копится в build-каталоге
  раннера (каждый гейт и каждая ночь добавляют `results/<run-id>/`).
- `docs/ops/race-hunting.md` §6 говорит «промоушен — отдельное решение» и не
  называет, на каком основании оно принимается.

## Design

1. **Шаг 4 в `maintenance:cleanup`**: `find "$CI_PROJECT_DIR/tests/race/results"
   -mindepth 1 -maxdepth 1 -mtime +30 -print -exec rm -rf {} +` — удаляет
   каталоги прогонов и верхнеуровневые логи старше 30 дней, печатает каждый
   удалённый путь (`removed old race artifact: …`). Корень не удаляется,
   свежий прогон его и так создаёт. Образ `docker:24` (busybox `find`) это
   поддерживает; проверено на макете каталога.
2. **Критерий промоушена** в §6: находка (`bug`/`probabilistic bug`) → после
   фикса 10 подряд `clean` ночей в nightly → smoke остаётся минутами →
   решение владельца записано в файле пробы. Иначе проба живёт в nightly.

Страж от повторного расхождения: два контрактных теста в
`tests/race/test_contour_contract.py` — CI-джоб обязан называть
`tests/race/results` и `-mtime +30`, документ обязан содержать критерий.

## Acceptance Criteria

- [x] **AC1** `maintenance:cleanup` удаляет артефакты прогонов старше 30 дней
      и печатает удалённое.
- [x] **AC2** Критерий промоушена записан в `docs/ops/race-hunting.md` §6 и
      подтверждён контрактным тестом.
- [x] **AC3** `tests/quality_gate` + `tests/race` — **196 passed**;
      `lane.py check` зелёный.

## Design gate

- Level: micro (CI-шаг + абзац документации, поведение продукта не меняется)
- Approved: Dmitry 2026-12-04 — «Давай добивать остатки»

## Evidence

- Макет каталога: 40-дневный `results/<run-id>/` и старый лог удалены,
  свежий прогон остался (`removed old race artifact: …`).
- `python -m pytest tests/quality_gate tests/race -q -o pythonpath=.` —
  **196 passed** (194 + 2 новых контрактных теста).
- `python scripts/lane.py check` — см. блок ниже.

## Develop evidence (2026-12-04)

- MR **!195** слит: merge commit `0bf178e8a206`, develop сдвинут.
- develop-пайплайн **816** (`c18f19b9`): `quality:gate` (7335) — `exit 0`,
  `RCs: e2e=0 e2e_fe=0 chaos=0 security=0 perf=0 race=0`.
- Шаг 4 живёт в джобе `maintenance:cleanup` (`find … -mtime +30 -print -exec
  rm -rf {} +`), контрактный тест не даёт ему исчезнуть.
