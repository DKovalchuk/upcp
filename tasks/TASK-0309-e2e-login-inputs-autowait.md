# TASK-0309 — Флак e2e: `count()` без авто-ожидания на странице логина

**Status:** done (2026-12-03)
**Level:** micro
**Branch:** `fix/e2e-login-inputs-autowait`
**Created:** 2026-12-03
**Source:** develop-пайплайн 766, `e2e_fe=1`

## Micro-design

- **Что:** в `frontend/e2e/auth.spec.ts` два теста читали DOM одноразово
  (`locator.count()`) после фиксированной паузы `1000 мс`. На медленном ранере
  SPA ещё не отрисовала форму → `count = 0`, тест падал (`form inputs`,
  1 из 155).
- **Где:** `frontend/e2e/auth.spec.ts` — `login page has form inputs` (падение)
  и `login page has submit button` (тот же анти-паттерн, упадёт следующим).
- **Как проверить:** локально `npx playwright test e2e/auth.spec.ts -g "login
  page has"` → 3 passed; в develop-гейте `e2e_fe=0`.

## Что изменено

Вместо `waitForTimeout(1000)` + `count()` — авто-ожидание:

```ts
await expect(page.locator('input').nth(1)).toBeVisible({ timeout: 10_000 });
expect(await page.locator('input').count()).toBeGreaterThanOrEqual(2);
```

`expect(locator)` ретраит до появления элемента, `count()` — нет; правило
проекта («e2e helpers must click with auto-wait, never probe one-shot») просто
не было соблюдено в этих двух тестах.

## Evidence

- Локальный прогон: `3 passed (5.3s)` (включая ранее падавший тест).
- Причина — не регрессия UI: на скриншоте падения страница пустая (SPA не
  успела), 153 остальных теста прошли; тот же тест зелёный при повторном
  прогоне.

## Design gate

- Level: micro
- Design: этот раздел
- Open questions: 0
- Approved: Dmitry 2026-12-03 — «Разбери сейчас (Recommended)»
