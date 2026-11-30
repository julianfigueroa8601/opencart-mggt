const { test, expect } = require('playwright/test');

const gtqPerUsd = 7.65281;
const gtqAmount = /^Q\d{1,3}(?:,\d{3})*\.\d{2}$/;
const groupedGtqAmount = /^Q[1-9]\d{0,2}(?:,\d{3})+\.\d{2}$/;

async function choose(page, formId, code) {
  const form = page.locator(`#${formId}`);
  await form.locator('[data-bs-toggle="dropdown"]').click();
  await form.locator(`[data-code="${code}"]`).click();
}

async function openProduct(page, name) {
  await page.goto(`/index.php?route=product/search&search=${encodeURIComponent(name)}`);
  await page.locator('.product-thumb h4').getByRole('link', { name, exact: true }).click();
  await expect(page.locator('#product-info h1')).toHaveText(name);
}

test('Spanish and formatted GTQ are defaults with English and USD selectable', async ({ page, browser }) => {
  await page.goto('/');
  await expect(page.locator('html')).toHaveAttribute('lang', 'es');
  await expect(page.locator('#form-currency .dropdown-toggle strong')).toHaveText('Q');

  await openProduct(page, 'Canon EOS 5D');
  const title = page.locator('#product-info h1');
  const price = page.locator('#product-info .price-new').first();
  await expect(price).toHaveText(gtqAmount);
  const originalGtq = await price.innerText();
  await expect(page.locator('#button-cart')).toHaveText('Agregar al carro');
  await expect(page.locator('#form-product select[name^="option["]').first()).toBeVisible();
  const flag = page.locator('#form-language .dropdown-toggle img');
  await expect(flag).toHaveAttribute('src', /\/catalog\/language\/es-cl\/es-cl\.png$/);
  await expect.poll(() => flag.evaluate(image => image.naturalWidth)).toBeGreaterThan(0);

  await choose(page, 'form-language', 'en-gb');
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expect(page).toHaveURL(/[?&]language=en-gb(?:&|$)/);
  await expect(title).toHaveText('Canon EOS 5D');
  await expect(page.locator('#button-cart')).toHaveText('Add to Cart');
  await choose(page, 'form-currency', 'USD');
  await expect(price).toHaveText(/^\$[\d,]+\.\d{2}$/);
  const usd = Number((await price.innerText()).replace(/[$,]/g, ''));
  expect(usd).toBeGreaterThan(0);
  const gtq = Number(originalGtq.replace(/[Q,]/g, ''));
  expect(Math.abs(gtq - usd * gtqPerUsd)).toBeLessThan(0.06);

  await choose(page, 'form-language', 'es-cl');
  await expect(page.locator('html')).toHaveAttribute('lang', 'es');
  await choose(page, 'form-currency', 'GTQ');
  await expect(price).toHaveText(originalGtq);
  await openProduct(page, 'MacBook');
  await expect(price).toHaveText(groupedGtqAmount);
  await page.locator('#button-cart').click();
  await expect(page.locator('#alert .alert-success')).toContainText('MacBook');
  await page.goto('/index.php?route=checkout/cart&language=es-cl');
  const cart = page.locator('#shopping-cart');
  await expect(cart.getByRole('heading', { name: 'Carro de compras' })).toBeVisible();
  await expect(cart.locator('tbody tr').filter({ hasText: 'MacBook' }).locator('td').last()).toHaveText(groupedGtqAmount);
  await expect(cart.locator('#checkout-total tr').last().locator('td').last()).toHaveText(groupedGtqAmount);

  const adminContext = await browser.newContext();
  try {
    const admin = await adminContext.newPage();
    const adminUrl = new URL('/admin/', process.env.CANDIDATE_URL).href;
    await admin.goto(adminUrl);
    const username = admin.locator('label[for="input-username"]');
    await expect(username).toHaveText('Nombre de usuario');
    await adminContext.addCookies([{ name: 'language', value: 'en-gb', url: adminUrl }]);
    await admin.reload();
    await expect(username).toHaveText('Username');
  } finally {
    await adminContext.close();
  }
});
