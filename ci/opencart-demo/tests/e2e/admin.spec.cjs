const fs = require('fs');
const { test, expect } = require('playwright/test');

test.use({ screenshot: 'off', trace: 'off', video: 'off' });
test('administrator can sign in and reach dashboard', async ({ page }) => {
  test.skip(!process.env.TEST_CREDENTIALS_FILE, 'A protected test credential file is required');
  const credentials = JSON.parse(fs.readFileSync(process.env.TEST_CREDENTIALS_FILE, 'utf8'));
  await page.goto('/admin/');
  await page.locator('#input-username').fill(credentials.username);
  await page.locator('#input-password').fill(credentials.password);
  await page.locator('#form-login button[type="submit"]').click();
  await expect(page).toHaveURL(/user_token=/);
  await expect(page.locator('#content')).toBeVisible();
  await expect(page.locator('#menu')).toBeVisible();
});
