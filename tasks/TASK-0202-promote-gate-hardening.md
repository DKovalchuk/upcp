# TASK-0202 — Hardening: обходы promote/sync-гейта

**Spec:** `specs/SPEC-0032-branch-graph.md` (§8, security-аспект)
**Design:** design/DESIGN-0032-branch-graph.md (§2.5, §6) — требуется delta
**Status:** design
**Level:** feature
**Source:** pilot cybersecurity-engineer 2026-11-11 (TASK-0199)
**Created:** 2026-11-11

## Goal

Закрыть пути обхода гейта продвижения трека, найденные security-пилотом,
не меняя процесс `track → slice MR → batch`.

## Findings (пилот)

1. **Medium-High** — `sync:check`/`promote:slice` включаются только по
   имени ветки (`CI_MERGE_REQUEST_SOURCE_BRANCH_NAME =~ /^track\//`,
   `.gitlab-ci.yml`); слайс из `feat/x` вообще не проверяется.
2. **Medium** — конфиг и `scripts/ci/track-sync.sh` исполняются из
   source-ветки MR; `TRACK_SYNC_NOW`/`TRACK_SYNC_MAX_AGE_HOURS` читаются из
   окружения → MR может добавить `variables` и сделать гейт зелёным.
3. **Medium** — нет `CODEOWNERS` на `.gitlab-ci.yml`/`scripts/ci/`,
   защищённые ветки и «Pipelines must succeed» не зафиксированы в репозитории.
4. **Low** — `promote:slice` не привязан к SHA: перезапуск на старом
   пайплайне возможен (TOCTOU).
5. **Low** — плавающие `python:3.12-slim` и `apt-get install git` без пина.

## Non-goals

- Не менять правила треков/батчей и не вводить Premium-механизмы.
- Не менять продуктовый код и БД.

## Design (заполнить при старте)

Варианты (выбрать и зафиксировать):

- **A.** Гейт для всех MR в `develop`, трек-специфика определяется по
  merge-base/diff, а не по имени ветки; цена — возможные ложные блокировки.
- **B.** Оставить имя ветки как процесс, но перенести авторитет на
  protected `develop` + approval rule + CODEOWNERS; гейт — сигнал, не
  граница.
- **C.** Гибрид: A для `track/*`, B для всех остальных.

Обязательные меры независимо от варианта:

- убрать env-override из CI (`TRACK_SYNC_NOW`/`MAX_AGE_HOURS` — только под
  `--self-test`);
- печатать и сверять `git rev-parse HEAD` с SHA MR;
- `CODEOWNERS` на `.gitlab-ci.yml`, `scripts/ci/`, `specs/`, `design/`;
- pin образов по digest и версии git;
- серверные настройки (protected branches, «Pipelines must succeed»,
  approvals) — чек-лист с доказательством через API.

## Acceptance Criteria

- **AC1.** Негатив: MR из не-`track` ветки не может обойти обязательный
  гейт (или зафиксировано решение B с проверкой approval rule).
- **AC2.** MR с `variables: TRACK_SYNC_NOW=...` не проходит гейт.
- **AC3.** `promote:slice` привязан к SHA MR; перезапуск старого пайплайна
  не даёт «passed».
- **AC4.** `CODEOWNERS` и серверные настройки подтверждены артефактом API.
- **AC5.** Образы/пакеты гейта запинены; diff только CI/CODEOWNERS/доки.

## Design gate

- Level: feature
- Design: delta к DESIGN-0032 (создать при старте)
- Red evidence: контракт-тесты YAML/скрипта (red до правок)
- Open questions: 2 — вариант A/B/C; где живёт чек-лист серверных настроек
- Approved: — (ожидается)

## DoD

- [ ] AC1–AC5 с evidence.
- [ ] Design approved до изменений CI.
- [ ] PROJECT_STATUS/CHANGELOG обновлены.
