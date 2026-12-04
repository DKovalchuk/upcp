# TASK-0186 — Обзор проекта: health-виджеты по UUID, а не slug

**Spec:** mini-spec (AC ниже). Баг-репорт владельца 2026-11-08, п.1:
«Путь `http://upcp.local:3073/api/v1/projects/upcp/health` не найден.
Это на обзорном дашборде проекта, данные о здоровье проекта».

**Status:** DONE 2026-11-08
**Branch:** `feature/TASK-0186-dashboard-delivery-observability`
**Created:** 2026-11-08

## Root cause

`frontend/src/components/project/ProjectOverview.tsx` передаёт в виджеты
`project.slug` (`upcp`) вместо `project.id` (UUID):

```tsx
const projectId = project.slug || '';
```

`GET /api/v1/projects/{project_id}/health` ищет проект через
`session.get(Project, project_id)` — по первичному ключу. Slug даёт 404.
Тот же slug уходит в `TaskDistributionChart`, `VelocitySparkline` и
`RecentActivity` (audit-events), поэтому ломаются все четыре виджета
обзора, а не только health.

Воспроизведено на живом dev 2026-11-08:

```text
GET /api/v1/projects/upcp/health                              -> 404
GET /api/v1/projects/42c5022e-...-175d16af9544/health         -> 200
```

## Scope

1. `ProjectOverview` принимает `id` и передаёт его в виджеты.
2. `HealthScoreCard`, `TaskDistributionChart`, `VelocitySparkline`,
   `RecentActivity` получают UUID (контракт не меняется).
3. Регрессионный тест: обзор запрашивает health по `id`, а не по slug.

## Acceptance Criteria

- [x] `ProjectOverview` рендерит виджеты с `project.id`.
- [x] Тест падает до фикса (slug в URL) и проходит после.
- [x] `npm run test` (493 passed), `npm run build` — зелёные.
- [x] Живая проверка на dev: виджеты обзора отдают данные (200).

## Test design (red → green)

| # | Тест | Тип |
|---|------|-----|
| T1 | `ProjectOverview` вызывает `fetchProjectHealth` с UUID | позитив |
| T2 | slug не попадает в URL health-запроса | негатив |

## Evidence

- Live `:3073`: `GET /api/v1/projects/<uuid>/health` → **200**;
  `GET /api/v1/projects/upcp/health` → **404** (API resolves the PK).
- Headless browser on `/projects/<uuid>`: карточка Health Score отрисована
  с реальными данными (`Health Score 0 Critical … 17 open issues`),
  `api_errors=[]` — все четыре виджета больше не получают 404.
- Frontend: `ProjectOverview` — 9 tests passed (включая регрессию
  «queries health and tasks by UUID, not by slug»).
- MR !116 merged into `develop` (pipeline 569 → deploy:dev).
