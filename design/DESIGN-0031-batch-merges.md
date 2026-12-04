# DESIGN-0031 — Batch merges: интеграционная ветка и один develop-пайплайн

**Spec:** `specs/SPEC-0031-batch-merges.md`
**Level:** feature
**Status:** DONE 2026-11-08 — TASK-0193/0194 closed
**Owner:** Dmitry
**Approved:** Dmitry 2026-11-08 — "Утверждаю — реализуй"

> Контракты и решения, не будущий код. Правила закреплены в `AGENTS.md`
> §4.2, `docs/10-git-conventions.md` и `docs/ops/merge-batches.md`.

## 1. Текущее состояние (сверено 2026-11-08)

### 1.1 Карта CI

| Файл | Строки | Что делает |
|------|--------|------------|
| `.gitlab-ci.yml` `workflow.rules` | 25–33 | пайплайны только для MR events, `develop`, `main`, tags, schedule |
| `quality:gate` | 327–364 | тяжёлый gate: `stage: quality`, timeout 1h30, `resource_group: quality-gate`, `needs: backend:test, backend:migrations`; rules — schedule + `develop` |
| `build:backend` / `build:frontend` | 493–562 | rules — `develop` / `main`; float-теги `dev` / `stage` |
| `deploy:dev` | 564–648 | rules — `develop`; один deploy на каждый push |
| MR tier | 101–306 | lint, typecheck, unit, migrations, SAST; `quality:gate` не запускается |

### 1.2 Как проходит merge сегодня

```text
feature branch → MR → develop
                  └─ MR pipeline: lint/test/migrations/SAST
develop push → quality:gate (1h30) → build → deploy:dev
```

Каждый MR, влитый отдельно, даёт полный develop-пайплайн и deploy:dev.
Документация процесса: `docs/10-git-conventions.md` (68 строк) — только
branching/commit rules; `docs/ops/ci-quality-gates.md` §1 — tier-таблица.
Папок/файлов для batch-процесса нет.

### 1.3 Ограничения

- GitLab удаляет source branch после merge (проект настроен на auto-delete) —
  cleanup и traceability должны это учитывать.
- `quality:gate` использует `resource_group: quality-gate` — батчи не должны
  запускать несколько тяжёлых gate параллельно; при выбранной схеме gate
  остаётся только на develop.
- Design Gate (SPEC-0030) действует для каждого member MR; батч не заменяет
  review отдельного MR.

## 2. Целевое устройство

### 2.1 `AGENTS.md` — §4.2 Batch merges (~35 строк, после §4.1)

- зачем: один тяжёлый develop-пайплайн на логический батч;
- состав: 2–5 approved MR одной спеки/области или зависимой цепочки;
- flow: `develop → batch/<area>-<slug>` → draft batch MR → member MR
  retarget → merge по порядку → freeze → green MR pipeline → merge в
  develop;
- запреты: hotfix/security-инцидент/rollback/несвязанные работы; новые
  коммиты в batch, кроме разрешения конфликтов;
- таймбокс 48 ч; один revert merge-коммита как rollback;
- ссылка на `docs/ops/merge-batches.md`.

### 2.2 `docs/10-git-conventions.md`

- branch naming: `batch/<area>-<slug>`;
- новый раздел «Batch merges»: шаги, retarget member MR, заморозка, merge,
  cleanup; ссылка на полный процесс;
- flow-схема: feature branches → member MRs → batch MR → develop;
- правило: approval member MR не отменяется батчем; если GitLab сбросил
  approval при retarget — Дмитрий подтверждает повторно.

### 2.3 `docs/ops/ci-quality-gates.md`

В §1 tier-таблицу добавить строку:

| Tier | Trigger | Content |
|------|---------|---------|
| Batch MR | `merge_request_event` from `batch/*` | тот же MR tier (lint/typecheck/unit/migrations/SAST); `quality:gate` не запускается |

Плюс примечание: тяжёлый gate — один раз на develop после merge батча;
экономия — N merge → 1 gate/deploy. Ссылка на `merge-batches.md`.

### 2.4 `docs/ops/merge-batches.md` (~150 строк)

1. Когда батчить / когда нет.
2. Состав и лимиты (2–5, одна область, ≤48 ч).
3. Пошаговый процесс (10 шагов из спеки §5).
4. Batch MR: обязательные поля и шаблон.
5. Member MR: retarget, approval, порядок, конфликты.
6. Заморозка и интегральный MR-пайплайн.
7. Merge в develop и проверка develop-пайплайна/deploy.
8. Сбой, bisect, revert, follow-up.
9. Cleanup веток и журнал.
10. Журнал батчей (таблица) + метрики для retrospective.

### 2.5 `docs/templates/BATCH-template.md` (~70 строк)

- Batch ID, area/spec, rationale, develop baseline;
- members: MR / task / branch / status / pipeline;
- merge order;
- risks / migrations;
- rollback;
- freeze SHA;
- develop pipeline after merge;
- notes.

### 2.6 `docs/INDEX.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`

- INDEX: `ops/merge-batches.md` и `templates/BATCH-template.md`.
- PROJECT_STATUS: блок «Process — Batch merges» со ссылкой на SPEC-0031.
- CHANGELOG: `[Unreleased] → ### Process — Batch merges`.
- TASK-0192: расширить scope на batch-правила (bootstrap debt).

## 3. Решения и альтернативы

| ID | Решение | Почему |
|----|---------|--------|
| D1 | Интеграционная ветка `batch/<area>-<slug>` + один batch MR в develop | единственный способ получить один develop-пайплайн на группу MR (ответ Дмитрия 2026-11-08) |
| D2 | Тяжёлый `quality:gate` остаётся только на develop; CI не меняем | решение Дмитрия; минус — риск красного develop, принят с mitigation |
| D3 | Member MR retarget на batch-ветку | GitLab фиксирует их как merged; traceability и автоматический cleanup |
| D4 | 2–5 MR, одна спека/область, ≤48 ч | достаточно для экономии, мало для локализации сбоя и дрейфа |
| D5 | Batch MR — draft до заморозки; мерж только после зелёного MR-tier пайплайна | интегрированный HEAD проверен до develop |
| D6 | Журнал `merge-batches.md` + шаблон batch MR | traceability и материал для retrospective |
| D7 | Docs-only; без изменений CI/product-кода/БД/API | процесс, не функциональность |
| D8 | Риск красного develop принят; для рискованных батчей рекомендуется локальный gate | компенсация D2 без CI-изменений |

### Рассмотренные альтернативы

| Альтернатива | Почему отклонена |
|--------------|------------------|
| Merge window без интеграционной ветки | каждый merge всё равно запускает develop-пайплайн — экономии нет |
| Aggregate-MR с cherry-pick | хуже traceability, конфликты и дубли коммитов |
| Manual `quality:gate` на batch MR | отклонено Дмитрием: тяжёлый gate только на develop |
| Оставить member MR target develop и закрывать вручную | теряется статус merged и автоматический cleanup |
| Долгоживущая integration-ветка | дрейф, конфликты, не соответствует лимиту 48 ч |

## 4. Тесты и верификация

Изменение docs-only → **P12 exception**: red-тесты не пишутся.

| # | Проверка | Метод |
|---|----------|-------|
| V1 | Обязательные секции/фразы | `grep -nE "Batch merges\|batch/<area>\|BATCH-\|freeze" AGENTS.md docs/10-git-conventions.md docs/ops/merge-batches.md docs/templates/BATCH-template.md` |
| V2 | Все ссылки существуют | `test -f` для `docs/ops/merge-batches.md`, `docs/templates/BATCH-template.md` и ссылок из INDEX |
| V3 | Нет изменений CI/product | `git diff --stat` — только docs/specs/design/tasks |
| V4 | Лимиты размера | `docs/ops/merge-batches.md` ≤200, `BATCH-template.md` ≤100, `docs/10` ≤120 |
| V5 | Dry-run | заполнить `BATCH-template.md` для двух гипотетических MR без чтения кода |

## 5. Рефакторинг

| Триггер | Есть? | Решение |
|---------|-------|---------|
| Дублирование правил в `bootstrap_upcp.py` | да (уже есть) | расширить TASK-0192 |
| Дублирование процесса в docs/10 и merge-batches | риск | полный процесс — в merge-batches; в docs/10 — короткий указатель |
| `docs/10` > 120 строк | риск | держать коротким, детали — в merge-batches |

## 6. Rollout и rollback

1. Merge docs после approval (стек на SPEC-0030, пока Design Gate не влит).
2. Пилот: первый логический набор из 2–3 MR (например, Design Gate MR +
   batch-правила MR, если они независимы; иначе — следующий набор).
3. Через 2 батча или 2 недели — TASK-0195 retrospective: число
   develop-пайплайнов, длительность gate, сбои, время жизни батча.
4. Rollback: revert docs-коммита; CI и product-код не затронуты.

## 7. Декомпозиция

| Task | Scope | Зависит | Статус |
|------|-------|---------|--------|
| TASK-0193 | AGENTS §4.2; docs/10; ci-quality-gates §1; merge-batches; BATCH-template; INDEX; TASK-0192 scope | — | design (review pending) |
| TASK-0194 | PROJECT_STATUS + CHANGELOG + V1–V5 evidence | 0193 | backlog |
| TASK-0195 | retrospective batch merges | 0193 | backlog |

## 8. Открытые вопросы

Нет. Q1–Q4 закрыты Дмитрием 2026-11-08: интеграционная ветка, gate только
на develop, retarget member MR, лимиты 2–5 / одна область / ≤48 ч.

## 9. Approval log

| Дата | Событие | Кто | Формулировка |
|------|---------|-----|--------------|
| 2026-11-08 | Q1–Q4 answered | Dmitry | ветка + batch MR; gate на develop; retarget; 2–5 / область / 48 ч |
| 2026-11-08 | Design вынесен на review | Agent | SPEC-0031 + этот документ |
| 2026-11-08 | APPROVED | Dmitry | "Утверждаю — реализуй" |
