# TASK-0209 — Frontend-остатки M14: хит-зоны, scroll hints, lazy-диалоги

**Spec:** SPEC-0012 (frontend UI/UX)
**Design:** `## Design` при старте (standard)
**Status:** backlog
**Level:** standard
**Source:** сверочный аудит TASK-0207 (2026-11-12); остатки
TASK-0094 (5.1/5.2/5.3 + bundle budget) и TASK-0095 (4.4)
**Created:** 2026-11-12

## Goal

Довести до AC три небольших frontend-пункта, которые остались после
закрытия TASK-0094/0095:

1. **Хит-зоны и aria (TASK-0094 5.1/5.2).** Inline-кнопки удаления в
   `TaskDetailSheet.tsx` (~строки 426/456/489) — `h-6 w-6` (24 px, ниже
   44 px) и без `aria-label`.
2. **Scroll hint на таймлайне (TASK-0094 5.3).** `AuditPage.tsx` —
   таймлайн без `Table`/scroll-hint, хотя в AC таймлайн аудита указан.
3. **Lazy mount диалогов (TASK-0095 4.4).** Хук
   `hooks/use-lazy-mount.ts` применён только к TaskDetailSheet
   (`DeliveryPage.tsx:67`); диалоги ProjectDetail/Settings/ConfirmDialog
   монтируются всегда.

## Acceptance Criteria

- [ ] AC1: все icon-only кнопки в TaskDetailSheet имеют `aria-label` и
  хит-зону ≥ 44×44 px.
- [ ] AC2: таймлайн AuditPage показывает scroll hint на узких экранах
  (как таблицы).
- [ ] AC3: перечисленные диалоги не рендерятся до первого открытия
  (lazy mount), поведение после открытия не меняется.
- [ ] AC4: unit-тесты на aria-label/хит-зону и на lazy-mount; visual
  проверка на mobile-viewport.
- [ ] AC5: `npm run build` (tsc) и `npm test` зелёные.
- [ ] AC6 (из TASK-0094, AC не выполнен): бюджет чанков. Сейчас
  `Dashboard-*.js` 433.01 kB, `index-*.js` 468.97 kB raw (gzip 113.32 /
  145.52 kB) против AC «< 300 KB each». Решение владельца: либо разбить
  vendor-чанк и уложиться в 300 kB raw, либо переформулировать бюджет в
  gzip-терминах (≤ 160 kB) и зафиксировать в SPEC-0012.

## Verification

```bash
cd frontend && npm run build && npm test
```

Ручная проверка: 360 px viewport — кнопки не меньше 44 px, таймлайн
показывает fade, диалоги не в DOM до открытия.

## DoD

- [ ] Design `## Design` + approval (standard).
- [ ] AC1–AC5 с evidence.
- [ ] PROJECT_STATUS обновлён.
