import { test, expect } from '@playwright/test';

test.describe('Authentication', () => {
  // TASK-0139 fix (auth-gated notification polling) means the unauthenticated
  // page never issues notifications requests, so no 401-redirect can occur —
  // the previous route-mock workaround here is dead code and removed. The
  // heading guards below stay: they fail loudly if a redirect ever returns.
  test('redirects to login when not authenticated', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('domcontentloaded');
    await page.waitForTimeout(2000);
    const url = page.url();
    const isLogin = url.includes('/login') || await page.getByText('Sign in').isVisible().catch(() => false) || await page.getByText('Login').isVisible().catch(() => false);
    expect(isLogin).toBeTruthy();
  });

  test('login page has form inputs', async ({ page }) => {
    await page.goto('/login');
    // Auto-wait instead of a one-shot count(): the SPA renders after
    // domcontentloaded, and a fixed 1s sleep read 0 inputs on a slow runner
    // (2026-12-03, 1 failed of 155 in the develop gate).
    await expect(page.locator('input').nth(1)).toBeVisible({ timeout: 10_000 });
    expect(await page.locator('input').count()).toBeGreaterThanOrEqual(2);
  });

  test('login page has submit button', async ({ page }) => {
    await page.goto('/login');
    // Same anti-pattern as above: count() does not retry, so wait first.
    await expect(page.locator('button').first()).toBeVisible({ timeout: 10_000 });
    expect(await page.locator('button').count()).toBeGreaterThanOrEqual(1);
  });

  test('login page has password visibility toggle', async ({ page }) => {
    await page.goto('/login');
    await page.waitForLoadState('domcontentloaded');
    await page.waitForTimeout(1000);
    const passwordInput = page.getByRole('textbox', { name: 'Password' });
    await expect(passwordInput).toBeVisible({ timeout: 5000 });
    await expect(passwordInput).toHaveAttribute('type', 'password');
    const toggle = page.getByLabel('Show password');
    await toggle.click();
    await expect(passwordInput).toHaveAttribute('type', 'text');
    const hideToggle = page.getByLabel('Hide password');
    await expect(hideToggle).toBeVisible();
    await hideToggle.click();
    await expect(passwordInput).toHaveAttribute('type', 'password');
  });

  test('setup page has password visibility toggle', async ({ page }) => {
    await page.goto('/setup');
    await page.waitForLoadState('domcontentloaded');
    // Assert the setup form itself — login also has a Password textbox +
    // Show password toggle, so without this guard the test passed vacuously
    // whenever the page was bounced to /login.
    await expect(page.getByText('Create your admin account')).toBeVisible({ timeout: 5000 });
    const passwordInput = page.getByRole('textbox', { name: 'Password' });
    await expect(passwordInput).toBeVisible({ timeout: 5000 });
    await expect(passwordInput).toHaveAttribute('type', 'password');
    const toggle = page.getByLabel('Show password');
    await toggle.click();
    await expect(passwordInput).toHaveAttribute('type', 'text');
  });

  test('setup page has required fields', async ({ page }) => {
    await page.goto('/setup');
    await page.waitForLoadState('domcontentloaded');
    // Fail with a clear signal if the page got redirected to /login instead
    // of rendering the setup form (auth-gated polling keeps this stable —
    // see TASK-0139).
    await expect(page.getByText('Create your admin account')).toBeVisible({ timeout: 5000 });
    const inputs = page.locator('input');
    const count = await inputs.count();
    expect(count).toBeGreaterThanOrEqual(3);
  });
});
