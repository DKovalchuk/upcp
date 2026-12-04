# SPEC-0031 — Batch merges: логические группы MR перед develop

**Status:** DONE 2026-11-08 — TASK-0193/0194 closed; TASK-0195 backlog
**Created:** 2026-11-08
**Owner:** Dmitry
**Source:** запрос Дмитрия 2026-11-08 — объединять логичные наборы фич и
MR перед merge в develop, чтобы не гонять тяжёлый develop-пайплайн на
каждый MR.
**Design:** `design/DESIGN-0031-batch-merges.md`
**Tasks:** TASK-0193 (правила и шаблон), TASK-0194 (status/changelog),
TASK-0195 (retrospective, backlog)

## 1. Проблема

| # | Факт | Evidence |
|---|------|----------|
| 1 | Каждый merge в `develop` запускает тяжёлый пайплайн: `quality:gate` (timeout 1h30, эфемерный стек, e2e/chaos/security/perf) → `build` → `deploy:dev` | `.gitlab-ci.yml` `quality:gate` rules (`develop`), `build:*`/`deploy:dev` rules |
| 2 | MR-пайплайн лёгкий: lint/typecheck/unit/migrations/SAST, без `quality:gate` | `docs/ops/ci-quality-gates.md` §1 |
| 3 | N последовательных merge = N тяжёлых пайплайнов и N деплоев dev | следствие правил CI |
| 4 | Нет правила, объединяющего логически связанные MR в одну интеграцию | `docs/10-git-conventions.md`, `AGENTS.md` §4 |

Следствие: очередь и нагрузка на runner, медленная обратная связь,
дорогие промежуточные deploy:dev для полусобранных фич.

## 2. Цель

1. Мержить в `develop` **логическими батчами** из 2–5 утверждённых MR
   одной спеки/фичи или связанной цепочки задач.
2. Получать **один** тяжёлый develop-пайплайн и **один** deploy:dev на батч.
3. Сохранить индивидуальное review и approval каждого MR (Design Gate).
4. Держать батч короткоживущим (≤ 48 ч) и полностью traceable.

## 3. Non-goals

- Не менять CI: тяжёлый gate остаётся только на `develop` (решение
  Дмитрия 2026-11-08), новых CI-джоб нет.
- Не менять Design Gate и review-протокол member MR.
- Не вводить долгоживущие release/integration ветки.
- Не батчить hotfix, security-инциденты, rollback и несвязанные работы.
- Не менять продуктовый workflow UPCP.

## 4. Требования (Given/When/Then)

- **R1 (состав).** Given набор готовых MR, When формируется батч, Then в нём
  2–5 MR одной спеки/фичи или зависимой цепочки задач, каждый независимо
  approved и green на своём MR-пайплайне.
- **R2 (ветка).** Given состав батча, When начинается интеграция, Then из
  актуального `develop` создаётся `batch/<area>-<slug>` и draft batch MR
  в `develop`.
- **R3 (member MR).** Given одобренный member MR, When он входит в батч,
  Then его target меняется на batch-ветку и он мержится туда в порядке
  зависимостей.
- **R4 (заморозка).** Given все member MR влиты, When батч готов, Then
  batch-ветка замораживается, а интегральный MR-пайплайн (lint/test/
  migrations/SAST) зелёный на HEAD батча.
- **R5 (merge).** Given зелёный batch MR, When он мержится в `develop`,
  Then создаётся ровно один develop-пайплайн (`quality:gate` → build →
  deploy:dev).
- **R6 (сбой).** Given develop-gate упал после merge, When разбирается
  причина, Then виновник локализуется по списку member MR (bisect), батч
  откатывается одним revert merge-коммита или чинится follow-up MR; инцидент
  записан в журнал.
- **R7 (таймбокс).** Given батч живёт > 48 ч, When он не готов, Then он
  rebase-ится на `develop`, пайплайн перезапускается, либо батч
  распускается и MR мержатся по отдельности.
- **R8 (traceability).** Given любой батч, When он завершён, Then есть batch
  MR со списком member MR/задач/порядка/рисков/rollback и запись в
  `docs/ops/merge-batches.md`.
- **R9 (исключения).** Given hotfix, security-инцидент, rollback или
  несвязанные изменения, When принимается решение о merge, Then они не
  входят в батч и мержатся отдельно.
- **R10 (необязательность).** Given один готовый MR, When батч не даёт
  выгоды, Then он мержится напрямую; батчинг — оптимизация, не очередь.

## 5. Процесс

```text
develop
→ batch/<area>-<slug>              (ветка от develop)
→ draft batch MR → develop         (список member MR, порядок, риски, rollback)
→ member MR retarget → batch       (каждый approved и green)
→ merge members по порядку         (MWPS или merge после зелёного пайплайна)
→ freeze batch                     (никаких новых коммитов, кроме разрешения конфликтов)
→ batch MR pipeline green          (MR tier: lint/test/migrations/SAST)
→ merge batch MR → develop         (один quality:gate + build + deploy:dev)
→ verify develop pipeline + dev    (health, ключевые сценарии)
→ cleanup + journal                (ветки, журнал, PROJECT_STATUS)
```

Правила состава:

- одна спека/фича или зависимая цепочка задач;
- 2–5 MR; больше — делится на подбатчи;
- одна фраза-обоснование, почему эти MR вместе;
- нет пересекающихся файлов, либо конфликты разрешены до merge;
- schema-migration допускается только вместе с зависящим от неё кодом,
  порядок миграций указан в batch MR;
- auth/security изменения допускаются, если они часть той же фичи и явно
  перечислены в batch MR;
- hotfix, security-инцидент, rollback, «заодно»-правки — вне батча.

## 6. Сбой и откат

1. Если member MR конфликтует — конфликт разрешается в его ветке, не в
   batch-ветке; содержательная правка проходит review.
2. Если интегральный MR-пайплайн красный — виновник ищется по member MR
   (remove/revert по одному), затем исключается из батча или чинится.
3. Если develop-gate красный после merge — bisect по списку member MR;
   откат одним revert merge-коммита батча или follow-up MR; запись в
   журнал с указанием виновника.
4. Если батч старше 48 ч — rebase на develop и перезапуск; иначе распустить.

## 7. Метрики и журнал

`docs/ops/merge-batches.md` — таблица:

| Batch ID | Date | Area/Spec | Members | Batch MR | Develop pipeline | Result | Notes |
|----------|------|-----------|---------|----------|------------------|--------|-------|

Метрики для retrospective: число develop-пайплайнов до/после, длительность
`quality:gate`, число сбоев на батч, время жизни батча.

## 8. Acceptance Criteria

- **AC1.** Given `AGENTS.md`, When читаем §4.2, Then определены батч 2–5,
  интеграционная ветка, retarget member MR, заморозка, один develop-пайплайн,
  таймбокс и исключения.
- **AC2.** Given `docs/10-git-conventions.md`, When создаётся батч, Then
  есть имя ветки `batch/<area>-<slug>`, порядок шагов и правило retarget.
- **AC3.** Given `docs/ops/ci-quality-gates.md` §1, When смотрим tier-таблицу,
  Then batch MR описан как MR-tier, а тяжёлый gate — один раз на develop
  после merge.
- **AC4.** Given `docs/ops/merge-batches.md`, When планируется батч, Then
  есть процесс, шаблон batch MR, правила сбоя/отката и журнал.
- **AC5.** Given `docs/templates/BATCH-template.md`, When открывается batch
  MR, Then он содержит members, порядок, риски, rollback и ссылку на
  develop-пайплайн.
- **AC6.** Given `docs/INDEX.md`, When ищем процесс батчей, Then находим
  `ops/merge-batches.md` и шаблон.
- **AC7.** Given diff, When проверяем состав, Then нет изменений CI,
  product-кода, БД, API, auth и security.
- **AC8.** Given `PROJECT_STATUS.md` и `CHANGELOG.md`, When изменение
  завершено, Then есть запись о batch merges; CHANGELOG в `[Unreleased]`.
- **AC9.** Given TASK-0195, When спека закрывается, Then retrospective
  создан как backlog с триггером (2 батча или 2 недели).

## 9. Риски и mitigation

| Риск | Mitigation |
|------|------------|
| develop-gate красный после merge (gate только на develop) | маленькие батчи 2–5, заморозка, bisect по списку, один revert; для рискованных батчей — локальный gate |
| Долгоживущий батч расходится с develop | лимит 48 ч, rebase, роспуск |
| Retarget сбрасывает approval | повторное утверждение Дмитрием, если GitLab сбросил; diff не меняется |
| Батч скрывает контекст отдельного MR | batch MR перечисляет members/задачи/порядок; журнал |
| Слишком широкий батч | одна спека/область + одно предложение-обоснование |
| Экономия неочевидна | журнал и retrospective через 2 батча / 2 недели |

## 10. DoD

- [x] AC1–AC9 выполнены с evidence.
- [x] `AGENTS.md` §4.2 и `docs/10` согласованы; `docs/ops/merge-batches.md`
      ≤ 200 строк, шаблон ≤ 100.
- [x] Нет изменений CI/product-кода.
- [x] `PROJECT_STATUS.md`, `CHANGELOG.md`, TASK-0192 (bootstrap scope)
      обновлены.
- [x] Multi-factor analysis выполнен.

## 11. Декомпозиция

| Task | Scope | Зависит от | Status |
|------|-------|------------|--------|
| TASK-0193 | AGENTS §4.2; `docs/10`; `docs/ops/ci-quality-gates.md`; `docs/ops/merge-batches.md`; `docs/templates/BATCH-template.md`; `docs/INDEX.md`; TASK-0192 scope | — | DONE 2026-11-08 |
| TASK-0194 | `PROJECT_STATUS.md`, `CHANGELOG.md`, evidence | 0193 | DONE 2026-11-08 |
| TASK-0195 | retrospective batch merges (backlog) | 0193 | backlog |

## Design gate (эта спека)

- Level: feature
- Design: `design/DESIGN-0031-batch-merges.md`
- Red evidence: n/a (docs-only) — verification V1–V5
- Open questions: 0
- Review: Dmitry 2026-11-08 — Q1–Q4 answered
- Approved: Dmitry 2026-11-08 — "Утверждаю — реализуй"
- Approved scope: AC1–AC9, D1–D8
- Reopen: material change → `REOPENED` + new approval
