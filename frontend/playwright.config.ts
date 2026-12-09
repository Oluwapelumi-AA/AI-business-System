import { defineConfig } from "@playwright/test";

// End-to-end tests run against a live stack: API on :8000, this app on :3000,
// and a PostgreSQL the test can read (to fetch email tokens; see e2e/helpers.ts).
export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    launchOptions: process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : undefined,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  outputDir: "./e2e/.results",
});
