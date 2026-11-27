const { test, expect } = require('playwright/test');

async function search(page, term) {
  await page.goto('/');
  const form = page.locator('form').filter({ has: page.locator('input[name="search"]') }).first();
  await form.locator('input[name="search"]').fill(term);
  await form.locator('button[type="submit"]').click();
  await expect(page.locator('.product-thumb').filter({ hasText: term }).first()).toBeVisible();
}

let errors;
test.beforeEach(async ({ page }) => {
  errors = [];
  page.on('pageerror', e => errors.push(`JavaScript: ${e.message}`));
  page.on('response', response => {
    if (response.url().startsWith(new URL(process.env.CANDIDATE_URL).origin) && response.status() >= 400)
      errors.push(`HTTP ${response.status()}: ${new URL(response.url()).pathname}`);
  });
});
test.afterEach(async () => { expect(errors).toEqual([]); });

test('search, product image, reload, back and logo navigation', async ({ page }) => {
  await search(page, 'MacBook');
  const product = page.locator('.product-thumb').filter({ hasText: 'MacBook' }).first();
  await expect(product.locator('img')).toHaveJSProperty('naturalWidth', expect.any(Number));
  expect(await product.locator('img').evaluate(img => img.naturalWidth)).toBeGreaterThan(0);
  const name = (await product.locator('h4 a').innerText()).trim();
  await product.locator('.image a').click();
  await expect(page.locator('#product-info h1')).toHaveText(name);
  await page.reload();
  await expect(page.locator('#product-info h1')).toHaveText(name);
  await page.goBack();
  await expect(page.locator('.product-thumb').filter({ hasText: name }).first()).toBeVisible();
  await page.locator('#logo a').click();
  await expect(page.locator('#logo')).toBeVisible();
});

test('required Canon option is enforced and saved in cart', async ({ page }) => {
  await search(page, 'Canon');
  await page.locator('.product-thumb').filter({ hasText: 'Canon' }).first().locator('h4 a').click();
  await expect(page.locator('#product-info h1')).toContainText('Canon');
  await page.locator('#button-cart').click();
  await expect(page.locator('#form-product .invalid-feedback.d-block').first()).toBeVisible();
  const option = page.locator('#form-product select[name^="option["]').first();
  await expect(option).toBeVisible();
  const value = await option.locator('option').nth(1).getAttribute('value');
  const text = (await option.locator('option').nth(1).innerText()).trim().split(/\s*\(/)[0];
  expect(value).toBeTruthy();
  await option.selectOption(value);
  await page.locator('#button-cart').click();
  await expect(page.locator('#alert .alert-success')).toBeVisible();
  await page.goto('/index.php?route=checkout/cart&language=en-gb');
  await expect(page.locator('#shopping-cart')).toContainText('Canon');
  await expect(page.locator('#shopping-cart')).toContainText(text);
});

