const { defineConfig } = require('playwright/test');
if (!process.env.CANDIDATE_URL) throw new Error('CANDIDATE_URL is required');
const candidate = new URL(process.env.CANDIDATE_URL);
if (candidate.protocol !== 'https:' || candidate.pathname !== '/' || candidate.search || candidate.hash)
  throw new Error('CANDIDATE_URL must be an HTTPS origin with a trailing slash');
module.exports = defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  retries: 0,
  reporter: [['list'], ['junit', { outputFile: 'test-results/e2e.xml' }]],
  use: { baseURL: candidate.href, trace: 'off', screenshot: 'only-on-failure' },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1280, height: 800 } } },
    { name: 'mobile', use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
  ],
});

