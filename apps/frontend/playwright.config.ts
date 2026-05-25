import { defineConfig, devices } from "@playwright/test"

/**
 * Playwright E2E configuration for AI20K-013 Academic Document Workflow
 *
 * Assumes:
 *   - Backend FastAPI running on http://localhost:8000
 *   - Frontend Next.js running on http://localhost:3000
 *   - PostgreSQL, Redis, MinIO running via Docker Compose
 *
 * Run: npx playwright test
 * Debug: npx playwright test --headed --debug
 * Report: npx playwright show-report
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false, // sequential so DB state is predictable
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1, // single worker to avoid DB race conditions
  reporter: [
    ["html", { outputFolder: "playwright-report", open: "never" }],
    ["list"],
  ],

  use: {
    baseURL: process.env.FRONTEND_URL ?? "http://localhost:3000",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
  },

  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],

  // Start frontend dev server automatically if not already running
  // Comment this out if you start the server manually
  webServer: {
    command: "npm run dev",
    url: "http://localhost:3000",
    reuseExistingServer: true,
    timeout: 60_000,
    stdout: "ignore",
    stderr: "pipe",
  },
})
