const { defineConfig } = require('playwright/test');
if (!process.env.CANDIDATE_URL) throw new Error('CANDIDATE_URL is required');
const candidate = new URL(process.env.CANDIDATE_URL);
const loopbackHttp = process.env.DISPOSABLE_ALLOW_HTTP === '1' && candidate.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(candidate.hostname);
if ((!loopbackHttp && candidate.protocol !== 'https:') || candidate.pathname !== '/' || candidate.search || candidate.hash || candidate.username || candidate.password)
  throw new Error('CANDIDATE_URL must be an HTTPS origin with a trailing slash');
module.exports = defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  retries: 0,
  reporter: [['list'], ['junit', { outputFile: process.env.OPENCART_JUNIT_FILE || 'test-results/e2e.xml' }]],
  use: { baseURL: candidate.href, trace: 'off', screenshot: process.env.OPENCART_JUNIT_FILE ? 'off' : 'only-on-failure', launchOptions: process.env.PLAYWRIGHT_BROWSER_PATH ? { executablePath: process.env.PLAYWRIGHT_BROWSER_PATH } : {} },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1280, height: 800 } } },
    { name: 'mobile', use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
  ],
});


