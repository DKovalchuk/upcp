# TASK-0190 — Design Gate: правила, шаблоны, промпт

**Spec:** `specs/SPEC-0030-design-gate.md`
**Design:** `design/DESIGN-0030-design-gate.md`
**Status:** DONE 2026-11-08
**Level:** feature
**Branch:** `docs/TASK-0190-design-gate`
**Created:** 2026-11-08

## Goal

Встроить Design Gate в рабочие правила проекта: `AGENTS.md` §4.1,
`docs/04-spec-flow.md`, шаблоны SPEC/DESIGN/TASK, preflight в
`prompts/01`, навигацию в `docs/INDEX.md`.

## Non-goals

- Не менять product-код, БД, API, auth и security.
- Не синхронизировать `bootstrap_upcp.py` — TASK-0192.
- Не ретрофитить существующие задачи и спеки.
- Не бампать версию — CHANGELOG в `[Unreleased]` (TASK-0191).

## Design (delta к DESIGN-0030 §2)

| Файл | Изменение | Оценка |
|------|-----------|--------|
| `AGENTS.md` | §4 flow + §4.1 (~60 строк); правки §6/§7/§10/§11/§12 | ~90 строк |
| `docs/04-spec-flow.md` | переписать: lifecycle, уровни, P1–P17, approval, reopen, emergency, примеры | ≤ 250 строк |
| `docs/templates/SPEC-template.md` | новый | ≤ 100 строк |
| `docs/templates/DESIGN-template.md` | новый | ≤ 150 строк |
| `docs/templates/TASK-template.md` | новый | ≤ 150 строк |
| `prompts/01-task-implementation-template.md` | preflight + `Design:` в выводе | ~15 строк |
| `docs/INDEX.md` | строки про docs/04, шаблоны, `design/` | ~5 строк |

Требования к тексту правил:

- императивные, проверяемые формулировки;
- формат approval — ровно как SPEC-0030 §7;
- P1–P17 — единственный чек-лист завершения планирования;
- §4.1 не перенумеровывает существующие разделы;
- никакого будущего кода в шаблонах.

As-built deviation: дополнительно синхронизированы `README.md`,
`README.ru.md`, `UNIVERSAL_PROMPT.md`, `docs/06-tdd.md` — в них оставался
старый flow без gate. Docs-only, scope/AC не менялись.

## Acceptance Criteria

- **AC1.** `AGENTS.md` §4.1 определяет lifecycle, три уровня, запрет
  production-кода до approval, формат approval, reopen и emergency.
- **AC2.** `docs/04-spec-flow.md` содержит P1–P17 (бинарен + Evidence),
  review packet из 9 блоков и протокол approval/reopen.
- **AC3.** Три шаблона существуют, перечислены в `docs/INDEX.md`, покрывают
  обязательные секции; каждый ≤ 150 строк.
- **AC4.** `prompts/01` preflight останавливает standard/feature без
  `APPROVED`; red-тесты разрешены, production-код запрещён.
- **AC5.** `AGENTS.md` §6/§7/§10/§11/§12 согласованы с gate; номера разделов
  не изменены.
- **AC6.** `docs/04-spec-flow.md` ≤ 250 строк; `AGENTS.md` ≤ 400 строк.
- **AC7.** Diff не содержит product-кода, БД, API, auth, security.

## Verification

| # | Проверка | Метод |
|---|----------|-------|
| V1 | Заголовки/фразы на месте | `grep -nE "Design Gate|P1|APPROVED by Dmitry|REOPENED" AGENTS.md docs/04-spec-flow.md docs/templates prompts/01-task-implementation-template.md` |
| V2 | Ссылки существуют | `test -f` по путям, перечисленным в новых доках |
| V3 | Только документация | `git diff --stat` |
| V4 | Лимиты размера | `wc -l AGENTS.md docs/04-spec-flow.md docs/templates/*` |
| V5 | Walkthrough | заполнить `TASK-template.md` для учебной micro-задачи без чтения кода |

Red-тесты не пишутся: изменение docs-only, P12 exception из SPEC-0030 §4.

## Refactor check

| Триггер | Решение |
|---------|---------|
| Дублирование правил в `bootstrap_upcp.py` | TASK-0192 (backlog), срок — до следующего изменения scaffold |
| AGENTS.md приближается к 400 строкам | полный чек-лист в docs/04; пересмотр при > 400 |
| Дублирование шаблонов и docs/04 | шаблоны — структура, правила — только docs/04 |

## Open questions

Нет.

## Design gate

- Level: feature
- Design: `design/DESIGN-0030-design-gate.md`
- Red evidence: n/a (docs-only) — verification V1–V5
- Open questions: 0
- Review: Dmitry 2026-11-08 — Q1–Q3 answered
- Approved: Dmitry 2026-11-08 — "Утверждаю — реализуй"
- Approved scope: AC1–AC7, D1–D9
- Reopen: material change → `REOPENED` + new approval

## DoD

- [x] AC1–AC7 выполнены, evidence приложен.
- [x] `PROJECT_STATUS.md` и `CHANGELOG.md` обновлены (TASK-0191).
- [x] TASK-0192 создан как видимый долг.
- [x] Нет секретов и продуктовых изменений.
- [x] Multi-factor analysis выполнен (процесс, документация, тесты,
      безопасность, стоимость).

## Multi-factor analysis (2026-11-08)

| Aspect | Result |
|--------|--------|
| Requirements | Pass — уровни, lifecycle, P1–P17, approval, reopen, emergency, refactoring triggers закрывают запрос |
| Architecture | Pass — §4.1 внутри §4, без перенумерации; полный протокол в docs/04; шаблоны отдельно |
| Performance / cost | Pass — micro ≤ 30 мин; дизайн умеренный; нет нового тулинга |
| Security | Pass — product/auth/security не затронуты; approval только у Дмитрия |
| Reliability / observability | Pass — approval/reopen/as-built traceability; runtime не меняется |
| Test quality | Pass с оговоркой — V1–V5 + walkthrough; автоматического enforcement нет (L1) |
| Documentation | Pass — README EN/RU, UNIVERSAL_PROMPT, docs/06, INDEX, PROJECT_STATUS, CHANGELOG; bootstrap — TASK-0192 |
| DDD / API / data | Pass — изменений нет |

Findings: **L1 (low)** — gate держится на preflight/stop conditions, не на
CI; принято, пересмотреть при первом нарушении. **L2 (low)** — drift
`bootstrap_upcp.py`; TASK-0192. **L3 (low)** — `AGENTS.md` 365/400 строк;
пересмотр при > 400.

## Evidence

- V1: обязательные фразы найдены — `AGENTS.md:138` (§4.1), `:167`
  (`Approved: Dmitry`), `:171` (`REOPENED`); `docs/04-spec-flow.md:125`
  (P1–P17), `:79` (review packet), `:107` (approval); шаблоны содержат
  `## Design gate` / `## Micro-design`.
- V2: все 8 путей существуют (`test -f` — OK).
- V3: `git diff --stat` — только docs/specs/design/tasks/prompts; 10
  изменённых файлов, 294 insertion, 63 deletion; новых файлов 8.
- V4: `AGENTS.md` 365 строк (≤400), `docs/04` 211 (≤250), шаблоны 117/73/81
  (≤150).
- V5: walkthrough `/tmp/upcp-design-gate-walkthrough.md` заполнен по
  `TASK-template.md` без обращения к коду; все секции на месте.
- Diff: `AGENTS.md`, `docs/04-spec-flow.md`, `docs/06-tdd.md`,
  `docs/INDEX.md`, `prompts/01`, `README.md`, `README.ru.md`,
  `UNIVERSAL_PROMPT.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`;
  новые `specs/SPEC-0030`, `design/DESIGN-0030`, `docs/templates/*`,
  `tasks/TASK-0190/0191/0192`.
