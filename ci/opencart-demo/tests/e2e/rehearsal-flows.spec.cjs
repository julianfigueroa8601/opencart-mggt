const { readFileSync } = require('node:fs');
const { randomBytes } = require('node:crypto');
const { test, expect } = require('playwright/test');

test.use({ screenshot: 'off', trace: 'off', video: 'off' });

test.beforeEach(async ({ request }) => {
  const candidate = new URL(process.env.CANDIDATE_URL);
  if (process.env.DISPOSABLE_ALLOW_HTTP !== '1' || candidate.origin !== 'http://127.0.0.1:18083') {
    throw new Error('Rehearsal flows require the dedicated disposable loopback site');
  }
  const health = await request.get('/__opencart_demo_health', { maxRedirects: 0 });
  expect(health.ok()).toBe(true);
  expect((await health.text()).trim()).toMatch(/^opencart-demo:[a-z0-9-]+:candidate$/);
});

async function openProduct(page, name) {
  await page.goto('/index.php?route=common/home&language=en-gb');
  const search = page.locator('form').filter({ has: page.locator('input[name="search"]') }).first();
  await search.locator('input[name="search"]').fill(name);
  await search.locator('button[type="submit"]').click();
  await page.locator('.product-thumb h4').getByRole('link', { name, exact: true }).click();
  await expect(page.locator('#product-info h1')).toHaveText(name);
}

test('customer saves a favorite and compares two products', async ({ page }) => {
  await page.goto('/index.php?route=account/register&language=en-gb');
  const form = page.locator('#form-register');
  await form.locator('#input-firstname').fill('Demo');
  await form.locator('#input-lastname').fill('Tester');
  await form.locator('#input-email').fill(`wishlist-${randomBytes(8).toString('hex')}@example.invalid`);
  await form.locator('#input-password').fill(randomBytes(12).toString('hex'));
  const telephone = form.locator('#input-telephone');
  if (await telephone.isVisible()) await telephone.fill('1234567890');
  const terms = form.locator('input[name="agree"]');
  if (await terms.isVisible()) await terms.check();
  await form.getByRole('button', { name: 'Continue' }).click();
  await expect(page).toHaveURL(/account\/success/);

  await openProduct(page, 'iPhone');
  await page.locator('#product-info button.btn-lg[formaction*="account/wishlist.add"]').click();
  await expect(page.locator('#alert .alert-success')).toContainText('iPhone');
  await page.locator('#wishlist-total').click();
  await expect(page.locator('#account-wishlist tbody a', { hasText: 'iPhone' })).toBeVisible();

  for (const name of ['iPhone', 'MacBook']) {
    await openProduct(page, name);
    await page.locator('#product-info button.btn-lg[formaction*="product/compare.add"]').click();
    await expect(page.locator('#alert .alert-success')).toContainText(name);
  }
  await page.locator('#alert .alert-success a[href*="product/compare"]').click();
  const comparison = page.locator('#product-compare table');
  await expect(comparison.getByRole('link', { name: 'iPhone', exact: true })).toBeVisible();
  await expect(comparison.getByRole('link', { name: 'MacBook', exact: true })).toBeVisible();
});

test('changing cart quantity updates the total and removing the item empties the cart', async ({ page }) => {
  await openProduct(page, 'iPhone');
  await page.locator('#button-cart').click();
  await expect(page.locator('#alert .alert-success')).toContainText('iPhone');
  await page.goto('/index.php?route=checkout/cart&language=en-gb');

  const cart = page.locator('#shopping-cart');
  const item = cart.locator('tbody tr').filter({ hasText: 'iPhone' });
  const quantity = item.locator('input[name="quantity"]');
  const total = item.locator('td').last();
  await expect(quantity).toHaveValue('1');
  const originalTotal = await total.innerText();
  await quantity.fill('2');
  await item.locator('button[formaction*="checkout/cart.edit"]').click();
  await expect(total).not.toHaveText(originalTotal);
  await page.reload();
  await expect(quantity).toHaveValue('2');
  await expect(total).not.toHaveText(originalTotal);
  await item.locator('a[href*="checkout/cart.remove"]').click();
  await expect(cart).toContainText('Your shopping cart is empty!');
  await expect(item).toHaveCount(0);
});

test('admin product changes appear on the storefront', async ({ page, browser }, testInfo) => {
  test.setTimeout(60000);
  // The desktop and mobile projects share the disposable database and edit distinct products.
  const name = testInfo.project.name === 'mobile' ? 'iPod Touch' : 'iMac';
  const renamed = `${name} rehearsal ${randomBytes(4).toString('hex')}`;
  await openProduct(page, name);
  const englishProduct = new URL(page.url());
  englishProduct.searchParams.set('language', 'en-gb');
  const spanishProduct = new URL(englishProduct);
  spanishProduct.searchParams.set('language', 'es-cl');

  const { username, password } = JSON.parse(readFileSync(process.env.TEST_CREDENTIALS_FILE, 'utf8'));
  const admin = await browser.newContext();
  try {
    const editor = await admin.newPage();
    const adminUrl = new URL('/admin/', process.env.CANDIDATE_URL).href;
    await admin.addCookies([{ name: 'language', value: 'en-gb', url: adminUrl }]);
    await editor.goto(adminUrl);
    await editor.locator('#input-username').fill(username);
    await editor.locator('#input-password').fill(password);
    await editor.locator('#form-login button[type="submit"]').click();
    await editor.waitForURL(/user_token=/, { waitUntil: 'domcontentloaded', timeout: 15000 });

    const userToken = new URL(editor.url()).searchParams.get('user_token');
    const products = new URL('/admin/index.php', process.env.CANDIDATE_URL);
    products.search = new URLSearchParams({ route: 'catalog/product', user_token: userToken, filter_name: name });
    await editor.goto(products.href);
    const row = editor.locator('#product tbody tr').filter({ has: editor.getByRole('cell', { name, exact: true }) });
    await row.locator('a.btn-primary[href*="catalog/product.form"][href*="product_id="]').click();
    const englishTab = editor.locator('#tab-general a[href^="#language-"]').filter({
      has: editor.locator('img[src$="/en-gb.png"]'),
    });
    await expect(englishTab).toHaveAttribute('href', /^#language-\d+$/);
    const englishPanel = await englishTab.getAttribute('href');
    const field = editor.locator(`${englishPanel} input[name^="product_description"][name$="[name]"]`);
    const save = editor.locator('button[type="submit"][form="form-product"]');
    await englishTab.click();
    await expect(field).toHaveValue(name);
    await field.fill(renamed);
    await save.click();
    await expect(editor.locator('#alert .alert-success')).toBeVisible();
    try {
      await page.goto(englishProduct.href);
      await expect(page.locator('#product-info h1')).toHaveText(renamed);
    } finally {
      await editor.reload();
      await englishTab.click();
      await expect(field).toHaveValue(renamed);
      await field.fill(name);
      await save.click();
      await expect(editor.locator('#alert .alert-success')).toBeVisible();
    }
    await page.goto(englishProduct.href);
    await expect(page.locator('#product-info h1')).toHaveText(name);
    await page.goto(spanishProduct.href);
    await expect(page.locator('html')).toHaveAttribute('lang', 'es');
    await expect(page.locator('#product-info h1')).toHaveText(name);
  } finally {
    await admin.close();
  }
});
