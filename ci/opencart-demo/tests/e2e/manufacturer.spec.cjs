const { test, expect } = require('playwright/test');
const { createHash } = require('crypto');

// OpenCart 4.1.0.4 lists manufacturer names, not logos, on these pages.
// Verify both navigation and the exact source images referenced by its SQL.
for (const item of [
  { name: 'HTC', file: 'htc_logo.jpg', sha256: 'ae1ee2e895e84b7c80fe22cef321135c74cad7f5d387bdc351440cc9c005a64a' },
  { name: 'Hewlett-Packard', file: 'hp_logo.jpg', sha256: 'd48d838192e4bd481e89f52cc13ea1c828237107b01d12bba5f43cda13bd7096' },
]) {
  test(`manufacturer ${item.name} and pinned image`, async ({ page }) => {
    const list = await page.goto('/index.php?route=product/manufacturer&language=en-gb');
    expect(list.status()).toBe(200);
    await page.locator('#product-manufacturer').getByRole('link', { name: item.name, exact: true }).click();
    await expect(page.locator('#product-manufacturer h1')).toHaveText(item.name);
    const image = await page.goto(`/image/catalog/demo/${item.file}`);
    expect(image.status()).toBe(200);
    expect(createHash('sha256').update(await image.body()).digest('hex')).toBe(item.sha256);
    const decoded = await page.locator('img').evaluate(img => ({ complete: img.complete, width: img.naturalWidth, height: img.naturalHeight }));
    expect(decoded.complete).toBe(true);
    expect(decoded.width).toBeGreaterThan(0);
    expect(decoded.height).toBeGreaterThan(0);
  });
}
