# TASK-0196 — CI: track/spike-ветки, promote-гейт и sync-check

**Spec:** `specs/SPEC-0032-branch-graph.md`
**Design:** `design/DESIGN-0032-branch-graph.md`
**Status:** in_progress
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
| `scripts/ci/track-sync.sh` | алгоритм свежести (merge-base age + behind), `--self-test` на синтетических репозиториях |
| `backend/tests/test_ci_track_config.py` (или `tests/infrastructure/`) | контракт-проверка YAML: stage/job names, `when: manual`, `interruptible: false`, `needs` без frontend, отсутствие новых `schedule` |

## Acceptance Criteria

- **AC1.** CI Lint API принимает конфиг; стадия `promote` и три джоба
  присутствуют (SPEC AC1).
- **AC2.** Push в `track/*` запускает lint+typecheck+test; `promote:slice`
  требует ручного запуска (SPEC AC2).
- **AC3.** Рассинхронизированный track: `sync:check` красный, `promote`
  заблокирован; `BEHIND=0` при merge-base старше 48 ч — тоже красный
  (SPEC AC3, негатив + граница).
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

- [ ] AC1–AC6 с evidence.
- [ ] Design approved до production-изменений CI.
- [ ] Develop-пайплайн после merge зелёный, новых джобов нет.
- [ ] `PROJECT_STATUS.md`, CHANGELOG, `docs/10-git-conventions.md` (TASK-0197).
- [ ] Multi-factor analysis.
