const { test, expect } = require('playwright/test');

const gtqPerUsd = 7.65281;

async function choose(page, formId, code) {
  const form = page.locator(`#${formId}`);
  await form.locator('[data-bs-toggle="dropdown"]').click();
  await form.locator(`[data-code="${code}"]`).click();
}

test('Spanish storefront and admin are selectable with a converted GTQ cart', async ({ page, context }) => {
  await page.goto('/index.php?route=product/search&search=Canon');
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await page.locator('.product-thumb h4').getByRole('link', { name: 'Canon EOS 5D', exact: true }).click();
  const title = page.locator('#product-info h1');
  const price = page.locator('#product-info .price-new').first();
  await expect(title).toHaveText('Canon EOS 5D');
  await expect(price).toHaveText(/\$\s*\d/);
  const usd = Number((await price.innerText()).replace(/[^0-9.]/g, ''));
  expect(usd).toBeGreaterThan(0);

  await choose(page, 'form-language', 'es-cl');
  await expect(page.locator('html')).toHaveAttribute('lang', 'es');
  await expect(page).toHaveURL(/[?&]language=es-cl(?:&|$)/);
  await expect(title).toHaveText('Canon EOS 5D');
  await expect(page.locator('#button-cart')).toHaveText('Agregar al carro');
  await expect(page.locator('#form-product select[name^="option["]').first()).toBeVisible();
  const flag = page.locator('#form-language .dropdown-toggle img');
  await expect(flag).toHaveAttribute('src', /\/catalog\/language\/es-cl\/es-cl\.png$/);
  await expect.poll(() => flag.evaluate(image => image.naturalWidth)).toBeGreaterThan(0);

  await choose(page, 'form-currency', 'GTQ');
  const gtqAmount = /Q\s*[0-9.]+,\d{2}/;
  await expect(price).toHaveText(gtqAmount);
  const gtq = Number((await price.innerText()).replace(/[^0-9,]/g, '').replace(',', '.'));
  expect(Math.abs(gtq - usd * gtqPerUsd)).toBeLessThan(0.06);

  await page.goto('/index.php?route=product/search&language=es-cl&search=iPhone');
  const phone = page.locator('.product-thumb').filter({ has: page.getByRole('link', { name: 'iPhone', exact: true }) });
  await expect(phone).toBeVisible();
  await phone.locator('button[formaction*="cart.add"]').click();
  await expect(page.locator('#alert .alert-success')).toContainText('iPhone');
  await page.goto('/index.php?route=checkout/cart&language=es-cl');
  const cart = page.locator('#shopping-cart');
  await expect(cart.getByRole('heading', { name: 'Carro de compras' })).toBeVisible();
  await expect(cart.locator('tbody tr').filter({ hasText: 'iPhone' }).locator('td').last()).toHaveText(gtqAmount);
  await expect(cart.locator('#checkout-total tr').last().locator('td').last()).toHaveText(gtqAmount);

  await page.goto('/admin/');
  const username = page.locator('label[for="input-username"]');
  await expect(username).toHaveText('Username');
  await context.addCookies([{ name: 'language', value: 'es-cl', url: new URL('/admin/', process.env.CANDIDATE_URL).href }]);
  await page.reload();
  await expect(username).toHaveText('Nombre de usuario');
});
