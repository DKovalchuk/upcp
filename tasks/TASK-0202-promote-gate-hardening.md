# TASK-0202 — Hardening: обходы promote/sync-гейта

**Spec:** `specs/SPEC-0032-branch-graph.md` (§8, security-аспект)
**Design:** `design/DESIGN-0202-promote-gate-hardening.md` (approved
2026-11-12)
**Status:** DONE 2026-11-13 — member !147 → batch, batch MR !151 →
develop `e628788`, develop #659 all-green (16 jobs), dev `:3073` healthy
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

**Выбрано: B′ (Dmitry 2026-11-12).** Delta-дизайн —
`design/DESIGN-0202-promote-gate-hardening.md`; approval — «Утверждаю.»
Approval rules и CODEOWNERS-approvals в CE недоступны (API 404), поэтому
компенсация — owner-only merge + ручное ревью CI-diff; `.gitlab/CODEOWNERS`
фиксирует намерение, но не считается контролем.

## Implementation (2026-11-12)

**H2 — env override убран из CI.** `track-sync.sh` игнорирует
`TRACK_SYNC_NOW`/`TRACK_SYNC_MAX_AGE_HOURS` при `CI`; self-test —
через `TRACK_SYNC_SELFTEST=1`.

**H3 — SHA-привязка.** `--assert-sha` печатает
`sha=<HEAD> expected=<CI_COMMIT_SHA>` и падает при расхождении; вызов
добавлен в `sync:check`, `sync:check:track`, `promote:slice`.

**H4 — pinned runtime.** Все 8 `python:3.12-slim` →
`@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b`;
git ставится с `--no-install-recommends`.

**H5 — CODEOWNERS.** `.gitlab/CODEOWNERS` на `.gitlab-ci.yml`,
`scripts/ci/`, `specs/`, `design/` (декларация).

**H1 — server boundary: APPLIED 2026-11-12.** Protected `develop`/`main`
(push/merge = Maintainers, `allow_force_push: false`) +
`only_allow_merge_if_pipeline_succeeds=true` +
`only_allow_merge_if_all_discussions_are_resolved=true`. Выполнено через
`glab api` с `GITLAB_HOST=gitlab.local:8929` (владелец `dmitry.kovalchuk`):
дефолтная сессия `glab` — Developer-bot (access 30) и настройки не меняет.
Снимок и команды — `docs/ops/branch-tracks.md`.

**Red → green:** 4 новых контракт-чека падали до правок
(`env_overrides`, `assert_sha`, `codeowners`, `digest_pinned`), после —
**13 passed**. CI Lint API: `CI/CD YAML is valid!`.

## Acceptance Criteria

- **AC1.** Серверная граница применена и подтверждена API-снимком:
  `pipelines_must_succeed=true`, `discussions_resolved=true`,
  `develop`/`main` protected `push=[40] merge=[40]` (2026-11-12);
  негативная попытка merge при running-пайплайне → отклонена GitLab.
- **AC2.** MR с `variables: TRACK_SYNC_NOW=...` не проходит гейт — тест
  `test_env_overrides_are_ignored_in_ci` (green).
- **AC3.** `promote:slice` привязан к SHA MR —
  `test_assert_sha_binds_the_gate_to_the_mr_commit` (green) + вызов в job.
- **AC4.** `CODEOWNERS` есть (`test_codeowners_declares_gate_ownership`);
  серверные настройки подтверждены API-снимком (см. AC1/H1).
- **AC5.** Образы запинены (`test_gate_images_are_digest_pinned`); diff —
  CI/CODEOWNERS/docs/тесты.

## Evidence

```text
$ python -m pytest backend/tests/test_ci_track_config.py -q
13 passed, 1 warning in 0.89s

$ glab ci lint
✓ CI/CD YAML is valid!

$ GITLAB_HOST=gitlab.local:8929 glab api projects/10
pipelines_must_succeed = True
discussions_resolved   = True
develop push=[40] merge=[40] force_push=False
main     push=[40] merge=[40] force_push=False

# негатив AC1: pipeline running, merge от владельца
$ glab api --method PUT projects/10/merge_requests/147/merge
{"message":"405 Method Not Allowed"}
```

## Design gate

- Level: feature
- Design: `design/DESIGN-0202-promote-gate-hardening.md`
- Red evidence: 4 failed до реализации (см. Implementation)
- Open questions: 0 (Q1/Q2 закрыты дизайном: B′, таймаут drain — вне scope)
- Approved: Dmitry 2026-11-12 — "Утверждаю."

## DoD

- [x] AC1–AC5 с evidence.
- [x] Design approved до изменений CI.
- [x] PROJECT_STATUS/CHANGELOG обновлены.
