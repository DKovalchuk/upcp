# TASK-0193 — Batch merges: правила, шаблон, журнал

**Spec:** `specs/SPEC-0031-batch-merges.md`
**Design:** `design/DESIGN-0031-batch-merges.md`
**Status:** DONE 2026-11-08
**Level:** feature
**Branch:** `docs/TASK-0193-batch-merges`
**Created:** 2026-11-08

## Goal

Закрепить процесс логических батчей MR перед `develop`: `AGENTS.md` §4.2,
`docs/10-git-conventions.md`, `docs/ops/ci-quality-gates.md`, новый
`docs/ops/merge-batches.md`, шаблон batch MR, навигация.

## Non-goals

- Не менять `.gitlab-ci.yml` и любые CI-джобы: тяжёлый gate остаётся только
  на `develop`.
- Не менять product-код, БД, API, auth, security.
- Не батчить hotfix/security-инциденты/rollback.
- Не синхронизировать `bootstrap_upcp.py` — TASK-0192.

## Design (delta к DESIGN-0031 §2)

| Файл | Изменение | Оценка |
|------|-----------|--------|
| `AGENTS.md` | §4.2 Batch merges (~35 строк) после §4.1 | ~35 строк |
| `docs/10-git-conventions.md` | `batch/` naming + раздел Batch merges | ~35 строк |
| `docs/ops/ci-quality-gates.md` | строка Batch MR в §1 + примечание | ~10 строк |
| `docs/ops/merge-batches.md` | новый: процесс, лимиты, сбой, журнал | ≤ 200 строк |
| `docs/templates/BATCH-template.md` | новый: описание batch MR | ≤ 100 строк |
| `docs/INDEX.md` | строки про merge-batches и BATCH-template | ~4 строки |
| `tasks/TASK-0192-bootstrap-design-gate-sync.md` | расширить scope на batch-правила | ~3 строки |

As-built deviation: в §7 «Failure and rollback» вместо rebase батча
используется merge `origin/develop` в batch — rebase переписал бы
member merge-коммиты и потерял traceability. Scope/AC не менялись.

## Acceptance Criteria

- [x] **AC1** `AGENTS.md` §4.2: состав 2–5, ветка, retarget, заморозка,
      один develop-пайплайн, таймбокс 48 ч, исключения.
- [x] **AC2** `docs/10`: `batch/<area>-<slug>`, шаги, retarget, approval,
      cleanup.
- [x] **AC3** `docs/ops/ci-quality-gates.md` §1: batch MR = MR tier;
      тяжёлый gate — один раз на develop после merge.
- [x] **AC4** `docs/ops/merge-batches.md`: процесс, состав, сбой/откат,
      журнал, метрики.
- [x] **AC5** `docs/templates/BATCH-template.md`: members, порядок, риски,
      rollback, freeze SHA, develop pipeline.
- [x] **AC6** `docs/INDEX.md`: ссылки на процесс и шаблон.
- [x] **AC7** diff не содержит CI/product-кода; TASK-0192 обновлён.

## Verification

| # | Проверка | Метод |
|---|----------|-------|
| V1 | Обязательные секции | `grep -nE "Batch merges\|batch/<area>\|BATCH-\|freeze" AGENTS.md docs/10-git-conventions.md docs/ops/merge-batches.md docs/templates/BATCH-template.md` |
| V2 | Ссылки существуют | `test -f` по путям из INDEX и новых доков |
| V3 | Только документация | `git diff --stat` |
| V4 | Лимиты | `wc -l docs/ops/merge-batches.md docs/templates/BATCH-template.md docs/10-git-conventions.md` |
| V5 | Dry-run | заполнить `BATCH-template.md` для двух гипотетических MR |

Red-тесты не пишутся: изменение docs-only, P12 exception.

## Refactor check

| Триггер | Решение |
|---------|---------|
| Дублирование в `bootstrap_upcp.py` | расширить TASK-0192 |
| Дублирование процесса в docs/10 и merge-batches | полный процесс в merge-batches, в docs/10 — указатель |
| docs/10 > 120 строк | детали в merge-batches |

## Open questions

Нет.

## Design gate

- Level: feature
- Design: `design/DESIGN-0031-batch-merges.md`
- Red evidence: n/a (docs-only) — V1–V5
- Open questions: 0
- Review: Dmitry 2026-11-08 — Q1–Q4 answered
- Approved: Dmitry 2026-11-08 — "Утверждаю — реализуй"
- Approved scope: AC1–AC7, D1–D8
- Reopen: material change → `REOPENED` + new approval

## DoD

- [x] AC1–AC7 выполнены, evidence приложен.
- [x] `PROJECT_STATUS.md` и `CHANGELOG.md` обновлены (TASK-0194).
- [x] TASK-0195 retrospective создан.
- [x] Нет секретов и продуктовых/CI изменений.
- [x] Multi-factor analysis выполнен.

## Multi-factor analysis (2026-11-08)

| Aspect | Result |
|--------|--------|
| Requirements | Pass — батч 2–5, ветка, retarget, freeze, один develop-пайплайн, 48 ч, исключения |
| Architecture | Pass — полный процесс в `merge-batches.md`; AGENTS/docs/10 — короткие указатели; CI не менялся |
| Performance / cost | Pass — цель: N merge → 1 quality:gate + 1 deploy; риск красного develop принят Дмитрием |
| Security | Pass — hotfix/security-инциденты вне батча; product/auth не затронуты |
| Reliability / observability | Pass — журнал, freeze SHA, bisect, revert; метрики для retrospective |
| Test quality | Pass с оговоркой — docs-only V1–V5; процесс проверяется пилотом, не тестами (L1) |
| Documentation | Pass — AGENTS, docs/10, ci-quality-gates, INDEX, PROJECT_STATUS, CHANGELOG; bootstrap — TASK-0192 |
| DDD / API / data | Pass — изменений нет |

Findings: **L1 (low)** — процесс держится на дисциплине и журнале, без
CI-enforcement; пересмотреть после 2 батчей. **L2 (low)** — риск красного
develop после merge принят; mitigation — малый батч, freeze, bisect,
revert, локальный gate для рискованных. **L3 (low)** — `AGENTS.md` 397/400
строк; следующий рост требует вынести детали в docs.

## Evidence

- V1: `AGENTS.md:181` (§4.2), `:190` (`batch/<area>-<slug>`), `:191`
  (freeze); `docs/10:48` (Batch merges), `:58`; `docs/ops/merge-batches.md`
  (BATCH-, freeze, rollback); `BATCH-template.md` (BATCH-, members, freeze).
- V2: `docs/ops/merge-batches.md`, `docs/templates/BATCH-template.md`,
  `docs/10`, `docs/ops/ci-quality-gates.md` — все существуют.
- V3: `git diff --stat` — только docs; 7 изменённых файлов, +97/−7; новых
  файлов 7 (SPEC-0031, DESIGN-0031, TASK-0193/0194/0195, merge-batches,
  BATCH-template).
- V4: `AGENTS.md` 397 (≤400), `docs/10` 102 (≤120),
  `merge-batches.md` 180 (≤200), `BATCH-template.md` 60 (≤100).
- V5: dry-run `/tmp/upcp-batch-walkthrough.md` заполнен по шаблону для двух
  MR; все обязательные поля на месте.
- Files: `AGENTS.md` §4.2; `docs/10-git-conventions.md`;
  `docs/ops/ci-quality-gates.md` §1; `docs/ops/merge-batches.md`;
  `docs/templates/BATCH-template.md`; `docs/INDEX.md`;
  `PROJECT_STATUS.md`; `CHANGELOG.md`; `TASK-0192` scope.
