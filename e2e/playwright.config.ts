import { defineConfig, devices } from '@playwright/test';

// Runs inside the test stack (./test.sh e2e): the browser talks to the frontend's
// production build over the Compose network. One worker: tests share one database,
// one mail catcher and one fake AI server.
export default defineConfig({
  testDir: './specs',
  globalSetup: './support/global-setup.ts',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  forbidOnly: true,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [['list']],
  outputDir: '/tmp/e2e-results',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://frontend:3000',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
