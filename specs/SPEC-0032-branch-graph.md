# SPEC-0032 — Branch graph: track/spike-ветки и гейты продвижения

**Status:** approved (spec-level 2026-11-11; DESIGN-0032 утверждается отдельно)
**Created:** 2026-11-10
**Owner:** Dmitry
**Source:** видение `docs/14-dev-infra-vision.md` (approved 2026-11-10), сценарии S1/S2
**Vision:** docs/14-dev-infra-vision.md
**Design:** design/DESIGN-0032-branch-graph.md (TBD — после утверждения этой спеки)
**Tasks:** TASK-0196 (CI: workflow:rules + стадия promote + sync-check), TASK-0197 (правила и документация ветвления)

## 1. Problem

| # | Problem | Evidence | Consequence |
|---|---------|----------|-------------|
| 1 | Поток строго линейный: `feature/* → MR → develop → MR → main` | `docs/10-git-conventions.md`, `.gitlab-ci.yml` workflow:rules | Нет места долгим параллельным трекам |
| 2 | Крупная фича неделями держится в feature-ветке без правил синхронизации | текущий процесс | Дрейф от develop, конфликты, «merge hell» в конце |
| 3 | Research/experiment-работа не имеет отдельного режима: код спайка либо мержится как фича, либо теряется | практика работы | Знание не фиксируется, ценный код не возвращается управляемо |
| 4 | Gate-условия продвижения нигде не выражены: MR решает всё один | `.gitlab-ci.yml` | Нет механизма «только при X,Y,Z трек продвигается дальше» |

## 2. Goal

- **G1.** `track/<epic>` — ветки долгих фич (недели); mainstream не блокируется.
- **G2.** `spike/<topic>` — одноразовые research-ветки вне графа промоушена.
- **G3.** Mainstream (`feature → develop → main` + batch merges SPEC-0031) не меняется.
- **G4.** Gate-условия продвижения выражены в CI: автогейты (lint/test) + ручное подтверждение владельца.
- **G5.** Проверки — оппортунистические (push / перед slice-MR), без обязательных ночных scheduled-джоб.

## 3. Non-goals

- Не использовать Premium-механизмы (merge trains, deployment approvals,
  merged-results): инстанс — GitLab CE 19.2.4.
- Не вводить feature flags / flag-инфраструктуру в продукте.
- Не менять hotfix-поток и batch-правила SPEC-0031.
- Не строить multi-repo граф и не поддерживать несколько владельцев треков.
- Не автоматизировать перенос кода из spike (только чистые slice-MR вручную).

## 4. Methods

1. **Track-ветки + slice-promotion** — долгая фича живёт в `track/<epic>`,
   возвращается в develop малыми вертикальными slice-MR; обоснование:
   минимум изменений в текущем конвейере, mainstream не тормозит.
2. **Регулярная синхронизация merge-ом (не rebase)** — `develop → track`
   каждые 1–2 дня; обоснование: ветка «становится несливаемой постепенно»,
   а не в последний день.
3. **Оппортунистические проверки** — свежесть проверяется в пайплайне push
   в track и перед slice-MR; обоснование: GitLab на ноутбуке владельца и
   часто выключен ночью (G5, R9).
4. **Только бесплатные примитивы CE** — `needs` + `when: manual` +
   workflow:rules; обоснование: GitLab CE 19.2.4, никаких Premium-фич (G4).
5. Отклонено: *merge trains / deployment approvals* — требуют Premium;
   *trunk-based + feature flags* — средний горизонт, требует
   flag-инфраструктуры в продукте (см. Non-goals); *GitLab Flow
   environment-ветки* — дублируют среды, уже выраженные деплоем.

## 5. Architecture and design

Компоненты: ветки (`track/*`, `spike/*`), стадия `promote` в
`.gitlab-ci.yml`, job sync-check, правила в `docs/10-git-conventions.md`.

Поток продвижения:

```text
push в track → CI (lint, test) → sync-check свежести → slice-MR track→develop
→ автогейты зелёные → promote (when: manual, владелец) → merge
→ [2–5 связанных MR] → batch-путь SPEC-0031 → develop
```

Контракт promote-гейта (полная реализация — в DESIGN-0032):

```yaml
promote:slice:
  stage: promote
  needs: [lint, test:backend, test:frontend]
  when: manual
```

Spike: ветка `spike/<topic>` не имеет promote-джобов; её поток —
`эксперимент → отчёт в задачу/KB → удаление ветки`; ценный код возвращается
slice-MR-ами по общему потоку.

## 6. Requirements (Given/When/Then)

- **R1 (создание track).** Given эпик, оценённый в недели работы, When
  начинается трек, Then из актуального `develop` создаётся
  `track/<epic-slug>` (соглашение — `docs/10-git-conventions.md`), задача
  трека фиксирует цель, состав и time-box → AC4.
- **R2 (синхронизация).** Given активный track, When прошло 1–2 дня работы
  или готов slice-MR, Then `develop` влит в track (merge, не rebase);
  конфликты разрешаются в track-ветке → AC3.
- **R3 (slice-MR).** Given готовая вертикальная часть трека, When она
  возвращается в mainstream, Then открывается slice-MR `track → develop`
  малой группой; при 2–5 связанных MR slice проходит через batch-путь
  SPEC-0031 → AC2.
- **R4 (CI на треке).** Given push в `track/*`, When запускается пайплайн,
  Then выполняются те же lint+test, что и для feature-ветки; трек не может
  «тихонько» краснеть неделями → AC2.
- **R5 (promote-гейт).** Given slice-MR с зелёными автогейтами, When владелец
  подтверждает продвижением (manual-джоб `promote`), Then изменения влиты в
  `develop`; без подтверждения merge невозможен → AC1, AC2. Концепт — в §5.
- **R6 (spike).** Given исследовательский вопрос, When создаётся спайк,
  Then ветка `spike/<topic>` time-box-ится в задаче (без дефолта,
  решение 2026-11-11), живёт вне графа промоушена, результат — отчёт/знание
  в задачу/KB; ценный код возвращается только чистыми slice-MR, ветка
  удаляется → AC5.
- **R7 (spike не мержится целиком).** Given spike-ветка, When завершается
  спайк, Then полный merge `spike → develop` не является целью; знание
  переносится в задачу/KB, код — slice-MR по R3 → AC5.
- **R8 (sync-check, негатив).** Given track без синхронизации с `develop`
  > 2 дней, When открывается slice-MR или выполняется push, Then
  sync-check предупреждает и блокирует promote до выполнения R2 → AC3.
- **R9 (оппортунистические проверки).** Given GitLab на ноутбуке владельца
  и часто выключен ночью, When нужны проверки свежести, Then они
  выполняются на push в track и перед slice-MR, а не ночной
  scheduled-джобой → AC6.
- **R10 (граница: простой трека).** Given track без активности > 1 недели,
  When владелец возвращается к нему, Then перед slice-MR обязателен полный
  sync с `develop` + зелёный lint/test на HEAD трека; иначе slice-MR не
  открывается → AC3.

## 7. Acceptance criteria

- **AC1.** Given `.gitlab-ci.yml`, When прогнан GitLab CI Lint API, Then
  конфиг валиден: `workflow:rules` пропускает `track/*`/`spike/*`, стадия
  `promote` имеет `needs` + `when: manual`. Артефакт: ответ CI Lint API.
- **AC2.** Given pilot-track (`track/pilot-*`) с реальным slice-MR, When
  смотрим пайплайны, Then push в track даёт lint+test, promote требует
  ручного подтверждения. Артефакт: ссылки на пайплайны pilot-track.
- **AC3.** Given track без sync > 2 дней, When открыт slice-MR, Then
  sync-check сообщает о необходимости синхронизации, promote заблокирован.
  Артефакт: лог sync-check job в пайплайне.
- **AC4.** Given `docs/10-git-conventions.md`, When ищем правила ветвления,
  Then описаны `track/*`, `spike/*`, каденс синхронизации, slice-MR и гейты.
  Артефакт: раздел доки + строка в `docs/INDEX.md`.
- **AC5.** Given spike-ветка, When спайк завершён, Then в задаче есть
  отчёт/знание, ветка удалена, код (если был) влит slice-MR-ами, а не
  полным merge. Артефакт: задача спайка + история git.
- **AC6.** Given diff `.gitlab-ci.yml`, When проверяем состав, Then только
  бесплатные примитивы CE (`needs`, `when: manual`, workflow:rules,
  protected branches), ночных scheduled-джоб для свежести нет. Артефакт:
  diff + grep по `schedule`.
- **AC7.** Given mainstream-поток, When проверяем, Then правила
  `feature → develop → main` и batch-merge процесс не изменились. Артефакт:
  diff `.gitlab-ci.yml` (workflow:rules mainstream) + `docs/10-git-conventions.md`.

## 8. Testing and verification

**Test matrix:**

| AC | Уровень | Как проверяется |
|----|---------|-----------------|
| AC1 | CI-check | GitLab CI Lint API (конфиг до merge) |
| AC2 | integration (pilot) | Пайплайны pilot-track: push + manual promote |
| AC3 | integration (pilot) | Пайплайн с рассинхронизированным track (негативный сценарий) |
| AC4 | CI-check (docs) | Review доки в MR |
| AC5 | manual pilot | Задача спайка + git-история |
| AC6 | CI-check (diff) | diff + grep по `schedule`/Premium-ключам |
| AC7 | CI-check (diff) | diff workflow:rules mainstream |

**Red evidence:** n/a — verification plan. Именованный план:
1) CI Lint API на конфиг из TASK-0196 (GitLab должен быть запущен);
2) pilot-track прогон: push → lint+test → sync-check → promote (manual);
3) негатив: открыть slice-MR без sync > 2 дней → promote заблокирован.

**Verification commands/artifacts:**

```bash
# валидация конфига (GitLab запущен, токен — через git credential fill)
curl -s -H "Authorization: Bearer $TOKEN" \
  --data-binary @.gitlab-ci.yml \
  "http://gitlab.local:8929/api/v4/projects/10/ci/lint"
```

плюс ссылки на пайплайны pilot-track и логи sync-check в MR-описании.

**Observability:** статусы пайплайнов и джобов (`promote`, sync-check)
видны в GitLab UI/API — по ним владелец принимает решение о продвижении;
имена джобов фиксируются в DESIGN-0032 как единая точка мониторинга.
Наблюдаемость на уровне продукта (метрики/трейсы) не требуется — изменение
касается CI-конвейера, не runtime.

## 9. Practices

- Каденс: `develop → track` merge каждые 1–2 дня и обязательно перед
  каждым slice-MR (дом: `docs/10-git-conventions.md`, TASK-0197).
- Slice-MR ≤ одной batch-группы (2–5 MR), путь — batch-merge SPEC-0031.
- Time-box — обязательное поле задачи-спайка, без дефолта; продление —
  явное решение владельца (дом: регламент спайков в `docs/10-git-conventions.md`).
- Раз в 1–2 недели — ревью активных треков владельцем (устаревшие →
  решение R10/DESIGN: re-abandon или закрытие).
- Владелец трека — один (per track); promote-подтверждение только его.

## 10. Token economy and efficiency

Не применимо (персеби): спека не добавляет агентных прогонов и не влияет
на контекст-паки; единственная связь — задачи треков как контекст для
агентов, что уже покрыто `docs/07-token-economy.md`.

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Merge hell на долгом track | Высокое | Каденс R2 (1–2 дня), sync-check R8, малые slice-MR R3 |
| GitLab выключен ночью | Среднее | Оппортунистические проверки R9, никаких обязательных cron-джоб |
| Конфликт с batch-правилами SPEC-0031 | Среднее | Slice-MR идут через тот же batch-путь; R3 явно ссылается на SPEC-0031 |
| Спайк превращается в недели работы | Среднее | Time-box в задаче (R6), критерий остановки при создании спайка |
| Ручной promote замедляет поток | Низкое | Подтверждение только на переход track→develop; внутри трека — без гейтов |

## 12. Definition of Done

- [ ] AC1–AC7 satisfied with evidence (§8).
- [ ] DESIGN-0032 approved before production code (Design Gate, feature).
- [ ] Verification plan §8 green: CI Lint + pilot-track + негативный сценарий.
- [ ] Lint/type check green where configured.
- [ ] Docs (`docs/10-git-conventions.md`, `docs/INDEX.md`), `PROJECT_STATUS.md`, task status updated.
- [ ] No secrets introduced.
- [ ] Multi-factor analysis performed (AGENTS.md §12).
- [ ] Refactoring decision recorded.

## 13. Task decomposition

| Task | Scope | Depends on |
|------|-------|------------|
| TASK-0196 | CI: workflow:rules для `track/*`/`spike/*`, стадия `promote` (needs + when: manual), sync-check job; проверка по плану §8 (CI Lint API + pilot-track) | — |
| TASK-0197 | Правила ветвления и документация: `docs/10-git-conventions.md` (track/spike, каденс, slice-MR, гейты, регламент time-box спайков), INDEX | TASK-0196 (гейты уже определены) |

## Design gate

- Level: feature
- Design: `design/DESIGN-0032-branch-graph.md` (TBD — после утверждения спеки)
- Red evidence: n/a — verification plan (CI Lint API + pilot track pipeline + негативный sync-check сценарий, §8)
- Open questions: 1 —
  1. Поведение при простое track > 1 недели: автоподсказка re-abandon или
  только ручное решение владельца (R10 описывает минимум) — решить в DESIGN.
  - ~~Формат promote-гейта~~ — решено (Dmitry 2026-11-11): **только
  `when: manual`** после зелёных автогейтов, без дополнительных флагов.
  - ~~Дефолтный time-box спайка~~ — решено (Dmitry 2026-11-11): **без
  дефолта**; time-box фиксируется в задаче каждого спайка отдельно
  (обязательное поле задачи-спайка).
- Review: Dmitry 2026-11-11 — "Да, согласен" (spec review, включая
  директиву полноты: методы, архитектура, тестирование, практики)
- Approved: Dmitry 2026-11-11 — "Да, согласен" (spec-level; DESIGN-0032
  утверждается отдельно)
- Approved scope: track/spike-ветки, promote-гейт (manual), sync-check,
  документация; без Premium-механизмов и feature flags
- Reopen: material change → `REOPENED` + new approval
