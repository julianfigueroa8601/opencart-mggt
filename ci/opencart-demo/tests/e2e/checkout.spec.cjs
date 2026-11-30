const fs = require('fs');
const { randomBytes } = require('crypto');
const { test, expect } = require('playwright/test');
test.use({ screenshot: 'off', trace: 'off', video: 'off' });
test('offline checkout order appears in storefront and admin', async ({ page, browser }) => {
  test.skip(!process.env.TEST_CREDENTIALS_FILE, 'Requires isolated test credentials');
  const credentials = JSON.parse(fs.readFileSync(process.env.TEST_CREDENTIALS_FILE, 'utf8'));
  test.setTimeout(90000);
  await page.goto('/index.php?route=common/home&language=en-gb');
  await expect(page.locator('#form-currency .dropdown-toggle strong')).toHaveText('Q');
  const product = page.locator('.product-thumb').filter({ hasText: 'iPhone' }).first();
  await product.locator('button[formaction*="cart.add"]').click();
  await expect(page.locator('#alert .alert-success')).toBeVisible();
  await page.goto('/index.php?route=checkout/checkout&language=en-gb');
  await page.locator('#input-register').check();
  const suffix = randomBytes(12).toString('hex');
  await page.locator('#input-firstname').fill('Test');
  await page.locator('#input-lastname').fill('Buyer');
  const email = `test-${suffix}@example.invalid`;
  await page.locator('#input-email').fill(email);
  const telephone = page.locator('#input-telephone');
  if (await telephone.count()) await telephone.fill('1234567890');
  await page.locator('#input-shipping-address-1').fill('1 Test Street');
  await page.locator('#input-shipping-city').fill('Test City');
  await page.locator('#input-shipping-postcode').fill('12345');
  await page.locator('#input-shipping-country').selectOption({ label: 'United States' });
  await expect(page.locator('#input-shipping-zone option')).not.toHaveCount(1);
  await page.locator('#input-shipping-zone').selectOption({ label: 'California' });
  await page.locator('#input-password').fill('DemoPassword123');
  const registerAgree = page.locator('#input-register-agree');
  if (await registerAgree.isVisible()) await registerAgree.check();
  await page.locator('#button-register').click();
  await expect(page.locator('#button-payment-methods')).toBeVisible();
  if (await page.locator('#button-shipping-methods').count()) {
    await page.locator('#button-shipping-methods').click();
    await page.locator('#modal-shipping input[type="radio"]').first().check();
    await page.locator('#button-shipping-method').click();
    await expect(page.locator('#input-shipping-code')).not.toHaveValue('');
  }
  await page.locator('#button-payment-methods').click();
  await page.locator('#modal-payment input[value*="cod"]').check();
  await page.locator('#button-payment-method').click();
  await expect(page.locator('#input-payment-code')).toHaveValue(/cod/);
  const agree = page.locator('#input-checkout-agree');
  if (await agree.isVisible()) await agree.check();
  await expect(page.locator('#button-confirm')).toBeEnabled();
  await page.locator('#button-confirm').click();
  await expect(page).toHaveURL(/checkout\/success/);
  await page.goto('/index.php?route=account/order&language=en-gb');
  if (page.url().includes('account/login')) {
    await page.locator('#input-email').fill(email);
    await page.locator('#input-password').fill('DemoPassword123');
    await page.locator('#form-login button[type=submit]').click();
    await expect(page).toHaveURL(/account\/(account|order)/);
  }
  const detailLink = page.locator('a[href*="account/order.info"]').first();
  const href = await detailLink.getAttribute('href');
  const orderId = new URL(href, process.env.CANDIDATE_URL).searchParams.get('order_id');
  expect(orderId).toMatch(/^\d+$/);
  await detailLink.click();
  await expect(page.locator('body')).toContainText(orderId);
  const orderProducts = page.locator('#account-order table').filter({ has: page.locator('tr[id^="product-row-"]') });
  const storefrontTotal = orderProducts.locator('tbody tr').last().locator('td.text-end').last();
  await expect(storefrontTotal).toHaveText(/^Q[\d,]+\.\d{2}$/);
  const savedTotal = await storefrontTotal.innerText();
  const adminContext = await browser.newContext();
  try {
    const admin = await adminContext.newPage();
    const adminUrl = new URL('/admin/', process.env.CANDIDATE_URL).href;
    await adminContext.addCookies([{ name: 'language', value: 'en-gb', url: adminUrl }]);
    await admin.goto(adminUrl);
    await admin.locator('#input-username').fill(credentials.username);
    await admin.locator('#input-password').fill(credentials.password);
    await admin.locator('#form-login button[type="submit"]').click();
    await expect(admin).toHaveURL(/user_token=/);
    const token = new URL(admin.url()).searchParams.get('user_token');
    const destination = new URL('/admin/index.php', process.env.CANDIDATE_URL);
    destination.searchParams.set('route', 'sale/order.info');
    destination.searchParams.set('user_token', token);
    destination.searchParams.set('order_id', orderId);
    await admin.goto(destination.href);
    await expect(admin.locator('#content')).toContainText(orderId);
    await expect(admin.locator('#content')).toContainText('iPhone');
    await expect(admin.locator('#input-currency')).toHaveValue('GTQ');
    await expect(admin.locator('#order-total tr').last().locator('td').last()).toHaveText(savedTotal);
  } finally { await adminContext.close(); }
});








