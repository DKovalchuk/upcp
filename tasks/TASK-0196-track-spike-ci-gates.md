# TASK-0196 — CI: track/spike-ветки, promote-гейт и sync-check

**Spec:** `specs/SPEC-0032-branch-graph.md`
**Design:** `design/DESIGN-0032-branch-graph.md`
**Status:** DONE 2026-11-11
**Level:** feature
**Created:** 2026-11-11

## Goal

Дать долгим трекам собственный пайплайн и гейт продвижения: `track/*` и
`spike/*` запускают автогейты, slice-MR требует свежести с `develop` и
ручного подтверждения владельца. Mainstream-поток не меняется.

## Non-goals

- Не менять `quality:gate`, `deploy:*`, `build:*`, `publish:github`.
- Не добавлять токены, auto-merge и Premium-механизмы.
- Не трогать продуктовый код, БД, API.
- Документация ветвления — TASK-0197.

## Design (delta к DESIGN-0032 §2)

| Файл | Изменение |
|------|-----------|
| `.gitlab-ci.yml` | `workflow:rules` + `promote` stage; `sync:check`, `sync:check:track`, `promote:slice`; правила на lint/test jobs |
| `scripts/ci/track-sync.sh` | алгоритм свежести (дрейф от старейшего несинхронизированного коммита + behind), `--self-test` на синтетических репозиториях |
| `backend/tests/test_ci_track_config.py` (или `tests/infrastructure/`) | контракт-проверка YAML: stage/job names, `when: manual`, `interruptible: false`, `needs` без frontend, отсутствие новых `schedule` |

## Acceptance Criteria

- **AC1.** CI Lint API принимает конфиг; стадия `promote` и три джоба
  присутствуют (SPEC AC1).
- **AC2.** Push в `track/*` запускает lint+typecheck+test; `promote:slice`
  требует ручного запуска (SPEC AC2).
- **AC3.** Рассинхронизированный track: `sync:check` красный, `promote`
  заблокирован; дрейф > 48 ч (граница 48/48.1) — красный, дрейф в пределах
  grace — `pending`, но проходимый (SPEC AC3, негатив + граница).
- **AC4.** `spike/*` получает lint+typecheck и не получает promote/sync
  (DESIGN D1).
- **AC5.** Mainstream: develop-пайплайн после merge не содержит новых джобов
  (SPEC AC7).
- **AC6.** В diff нет новых `schedule`-джобов и Premium-ключей (SPEC AC6).

## Verification

| # | Проверка | Метод |
|---|----------|-------|
| V1 | CI Lint API | `curl ... /ci/lint` с телом `.gitlab-ci.yml` |
| V2 | Pilot track | `track/pilot-ci` push → пайплайн; slice MR → promote blocked → play → merge |
| V3 | Негатив/граница | self-test: fresh (0), stale age>48h (1), behind>0 (1) |
| V6 | Diff audit | `git diff` + `grep -n schedule` только по добавленным строкам |
| V7 | Регрессия mainstream | develop-пайплайн: состав джобов до/после |

Red evidence: `TRACK_SYNC_TEST=1 scripts/ci/track-sync.sh --self-test` —
сначала падает (скрипта нет), затем zелёный на трёх сценариях; контракт-тест
YAML — red до правки.

## Refactor check

| Триггер | Решение |
|---------|---------|
| `.gitlab-ci.yml` > 900 строк | долг: вынести include-файлы при следующем росте; зафиксировать в задаче |
| Дублирование логики в YAML | запрещено: один `scripts/ci/track-sync.sh` |

## Open questions

Нет.

## Design gate

- Level: feature
- Design: `design/DESIGN-0032-branch-graph.md`
- Red evidence: n/a до approval; после — self-test + YAML-контракт-тест
- Open questions: 0
- Approved: Dmitry 2026-11-11 — "Хорошо, утверждаю!" (DESIGN-0032)

## DoD

- [x] AC1–AC6 с evidence.
- [x] Design approved до production-изменений CI.
- [x] Develop-пайплайн после merge зелёный, новых джобов нет.
- [x] `PROJECT_STATUS.md`, CHANGELOG, `docs/10-git-conventions.md` (TASK-0197).
- [x] Multi-factor analysis.

## Evidence

- **AC1** — GitLab CI Lint API: `valid: true`, `errors: []`,
  `warnings: []` (до и после фикса `safe.directory`).
- **AC2** — pilot `track/pilot-ci`: push #605 success (`backend:lint`,
  `backend:typecheck`, `backend:test`, `backend:migrations`,
  `sync:check:track` → `sync: ok age=0h behind=0`); slice MR **!130**
  pipeline #606: `sync:check` success, `promote:slice` **manual**; после
  ручного запуска (job 4879) — `promotion gate passed — the owner may merge
  this slice MR`, pipeline success. MR закрыт без мержа (пилот).
- **AC3 (негатив + граница)** — `track/pilot-stale` (develop от
  2026-11-08 + новый CI): push #607 `sync:check:track` failed
  `sync: required age=75h behind=23` (pipeline success — `allow_failure`);
  MR **!131** pipeline #608: `sync:check` failed с тем же сообщением,
  `promote:slice` skipped, pipeline failed. MR закрыт без мержа.
  Локальный self-test: fresh/grace/stale — **3/3**.
- **AC4** — `spike/pilot-demo` push #600: только `backend:lint` и
  `backend:typecheck` (нет test/migrations/sync/promote).
- **AC5** — develop после мержей: pipeline **#596 success**,
  `quality:gate` success, в составе нет `sync:*`/`promote:*` джобов.
- **AC6** — контракт-тест `test_no_new_scheduled_jobs` (единственный
  scheduled джоб — `quality:gate`); в diff только `needs`/`when: manual`/
  workflow rules, без Premium-ключей.
- **Тесты** — `backend/tests/test_ci_track_config.py`: red **8 failed** →
  green **9 passed**; `scripts/ci/track-sync.sh --self-test` 3/3.
- **Найденный в пилоте дефект** — контейнер-раннер работает под другим
  UID: `git fetch` падал с `detected dubious ownership` (exit 128) до
  проверки. Фикс — `git config --global --add safe.directory
  "$CI_PROJECT_DIR"` в трёх джобах + регрессионный тест (red 1 failed →
  green); MR **!132 merged**.
- **MRs** — !128 (основная реализация), !132 (safe.directory) merged.
- **Пилотные ветки** — `track/pilot-ci`, `track/pilot-stale`,
  `spike/pilot-demo` удалены после снятия evidence.

## Multi-factor analysis (2026-11-11)

| Аспект | Результат |
|--------|-----------|
| Требования | AC1–AC6 покрыты живыми пайплайнами и негативом; SPEC-0032 R4–R10 выполнены |
| Архитектура | CI-only; логика в одном `track-sync.sh`; stage `promote` не влияет на develop/main |
| Производительность | sync-джобы — лёгкий python-slim без БД; тяжёлый gate остаётся develop-only |
| Безопасность | нет токенов и auto-merge; promote — человеческое действие; секретов нет |
| Надёжность/наблюдаемость | `sync:check`/`sync:check:track`/`promote:slice` + артефакт `track-sync.txt`; сообщения содержат age/behind |
| Тесты | контракт YAML + self-test на синтетических репозиториях; живой негатив age=75h |
| Документация | `docs/ops/branch-tracks.md`, docs/10, INDEX, CHANGELOG, PROJECT_STATUS |
| Долг | `.gitlab-ci.yml` 915 строк (триггер 900): вынести `include:` до следующего CI-роста; дедлайн — следующая задача, добавляющая > 50 строк CI |
