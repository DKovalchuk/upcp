# TASK-0185 — UI-логин: гонка после успешной аутентификации

**Spec:** mini-spec (AC ниже). Найдено 2026-11-07 при разборе жалобы
владельца «не могу залогиниться» на пересиженном dev.

**Status:** DONE (2026-11-07)
**Branch:** `feature/TASK-0185-login-race`
**Created:** 2026-11-07

## Симптом (воспроизведён)

`POST /auth/login` → **200**, `GET /auth/me` → **200**, токены сохранены в
`localStorage` (`upcp_access_token`/`upcp_refresh_token`), ошибок в консоли
нет — но SPA остаётся на `/login`. Прямой переход на `/` после этого
показывает дашборд, т.е. учётные данные и API в порядке.

## Причина

`LoginPage.handleSubmit` делает `setTokens(...)` → `navigate({to: '/'})`.
`AuthGuard` (`frontend/src/router.tsx`) пускает только при
`isAuthenticated = !!user`, а `user` заполняется асинхронно в
`AuthProvider.loadUser` (`/auth/me`). В момент навигации `user === null`,
`isLoading === false` → гард редиректит обратно на `/login`; когда `user`
приходит, обратной навигации нет. Дополнительно `/login` не редиректил уже
аутентифицированную сессию (перезагрузка на `/login` оставалась там).

## Фикс

- `AuthContext.setTokens`: пока `/auth/me` не завершится —
  `isLoading = true` (гард показывает fallback вместо редиректа).
- `LoginPage`: `useEffect` редиректит на `/` при
  `!isLoading && isAuthenticated` (перезагрузка на `/login`, возврат назад).

## Acceptance Criteria

- [x] **AC1** Сразу после `setTokens` (до ответа `/auth/me`) контекст
  отдаёт `isLoading=true`, `isAuthenticated=false`; после ответа —
  `true/true` и `isLoading=false`.
- [x] **AC2** Unit-тест на гонку падает без фикса и проходит с ним
  (red → green).
- [x] **AC3** `tsc --noEmit`, `oxlint` — чисто; `AuthContext` тесты 8/8.
- [x] **AC4** UI-проверка: логин на `/login` ведёт на `/` (дашборд)
  без ручной навигации.

## Evidence

- Red: `setTokens keeps the guard in loading until the user is fetched` —
  падает на старом коде (`isLoading=false` сразу после `setTokens`).
- Green: `vitest run src/contexts/AuthContext.test.tsx` → **8 passed**;
  `tsc --noEmit` exit 0; `oxlint` 0 warnings/0 errors.
- Live (после фикса, пересобранный фронтенд): вход `admin@upcp.dev` на
  `:3073` → редирект на `/`, дашборд с данными.
