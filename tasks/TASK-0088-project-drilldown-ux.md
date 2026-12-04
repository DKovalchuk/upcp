# TASK-0088 Project Drill-down UX

Status: backlog (переписана 2026-11-12 после аудита TASK-0207)
Milestone: M11
Spec: SPEC-0016
Depends: TASK-0084

## Goal

Deep navigation and URL state sync improvements.

## Shipped (evidence 2026-11-12)

- Breadcrumbs с deep links — `frontend/src/components/layouts/BreadcrumbBar.tsx`
  (+ `BreadcrumbBar.test.tsx`).
- URL-sync фильтров и пагинации — `frontend/src/hooks/use-filters.ts`,
  `hooks/use-url-pagination.ts`; применены в ProjectList, DeliveryPage,
  AuditPage, ReportsPage.
- ~~Saved views (localStorage)~~ — **OBSOLETE**: компонент отсутствует,
  пункт уже закрыт как removed в TASK-0108.

## Remaining acceptance criteria

- [ ] Deep links на сущности: component / module / feature / task.
  Сейчас маршруты есть только на секции проекта; выбранная задача —
  локальный state (`DeliveryPage.tsx:57`).
- [ ] URL-sync табов и режима списка/доски. `viewMode` — локальный state
  (`DeliveryPage.tsx:58`), табы TaskDetailSheet в URL не попадают.
- [ ] Клавиатурная навигация списка: `j` / `k`, `Enter`, `Esc`.
  Сейчас в `AppShell.tsx:28-35` только `Ctrl+K`, `?`, `Ctrl+J`, `g d/p/r/s`;
  PRD (`docs/prd/human-control-ux.md:198`) ожидает j/k.

## Verification

- Frontend: тесты на роутер/URL-хуки; ручное — открыть deep link сущности
  в новой вкладке, j/k перемещает выделение, табы восстанавливаются из URL.

## DoD

- [ ] Design `## Design` + approval (standard) при старте.
- [ ] Остаток AC закрыт с evidence.
- [ ] PROJECT_STATUS обновлён.
