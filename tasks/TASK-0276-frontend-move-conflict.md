# TASK-0276 — 409 от `/move`: доска перечитывает задачу

**Spec:** `specs/SPEC-0041-task-state-cas.md` (R6, AC6)
**Design:** `design/DESIGN-0041-task-state-cas.md` (D7)
**Status:** done (2026-12-04) — 409 от `/move` → сообщение + refetch
**Level:** feature (часть SPEC-0041)
**Branch:** `feature/SPEC-0041-task-state-cas`
**Created:** 2026-12-04
**Source:** SPEC-0041 — новый `409` у `PATCH`/`move` (TASK-0275)

## Проблема

После TASK-0275 доска может получить `409` на `/move`: пока карточку тащили,
задачу уже перевели (агент забрал, кто-то отменил). Сейчас фронтенд показывает
общую ошибку и оставляет карточку в неверной колонке — пользователь видит
неправду о состоянии.

## Scope

- клиент API: `409` от `/move` и `PATCH` пробрасывается как типизированный
  конфликт, а не как «неизвестная ошибка»;
- обработчик на доске: toast «Задача изменилась — обновляю», затем `refetch`
  списка задач (карточка встаёт в актуальный статус);
- тест: 409 → toast + refetch вызван, статус карточки берётся из ответа сервера.

## Acceptance criteria

- [x] **AC1** `409` от `/move` не считается сетевой ошибкой: показывается
      понятное сообщение и выполняется `refetch`.
- [x] **AC2** После `refetch` карточка стоит в статусе из сервера, а не в
      колонке, куда её перетащили.
- [x] **AC3** Unit-тест обработчика (`test_move_conflict_shows_a_toast_and_refetches`);
      остальные тесты фронтенда зелёные.

## Evidence (2026-12-04)

| Проверка | Результат |
|---|---|
| `npx vitest run src/hooks/use-tasks.test.tsx` | **2 passed** (409 → info + refetch; 500 → generic error) |
| `npx vitest run` (весь фронтенд) | **504 passed**, 61 файл |
| `tsc -b` / `oxlint` | exit 0 / 0 warnings |

- Реализация: `ApiError` (status) в `src/lib/api/client.ts`; `useMoveTask.onError`
  различает 409 и инвалидирует `['tasks']`, `['tasks', id]`,
  `['project-tasks']`.
- Red evidence: тест падал на `ApiError` (класса не было) и на отсутствии
  `onError`-ветки — 2 failed до реализации.

## Tests

| # | Test | Type |
|---|---|---|
| T1 | `test_move_conflict_shows_a_toast_and_refetches` | unit |
| T2 | ручная проверка доски: два клиента, один двигает, второй получает 409 | manual |

## Design gate

- Level: feature (наследует approval SPEC-0041)
- Design: DESIGN-0041 §3 (D7)
- Open questions: 0
- Approved: унаследован из SPEC-0041 — Dmitry 2026-12-04 «Утверждаю SPEC-0041»
