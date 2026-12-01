import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e-live',
  workers: 1,
  reporter: 'list',
  outputDir: '../.ui-test-results',
  use: {
    baseURL: 'http://127.0.0.1:5173',
    viewport: { width: 1440, height: 900 },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'local-live-api', use: { browserName: 'chromium', channel: 'chrome', viewport: { width: 1440, height: 900 } } }],
  webServer: {
    command: 'npm run dev -- --host 127.0.0.1 --port 5173 --strictPort',
    url: 'http://127.0.0.1:5173',
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
    env: { OPENENERGY_API_PROXY_TARGET: 'http://127.0.0.1:4173' },
  },
})
