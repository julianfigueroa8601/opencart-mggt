const { test, expect } = require('playwright/test');

// Initial smoke coverage only. Full acceptance and promotion remain blocked.
test('storefront, search and admin login render without page exceptions', async ({ page }) => {
  const exceptions = [];
  page.on('pageerror', error => exceptions.push(error.message));
  const response = await page.goto('/');
  expect(response.status()).toBeLessThan(400);
  await expect(page.locator('main')).toBeVisible();
  await expect(page.locator('input[name="search"]')).toBeVisible();
  await expect(page.locator('#logo a')).toBeVisible();
  const admin = await page.goto('/admin/');
  expect(admin.status()).toBeLessThan(400);
  await expect(page.locator('input[name="username"]')).toBeVisible();
  await expect(page.locator('input[name="password"]')).toBeVisible();
  expect(exceptions).toEqual([]);
});


