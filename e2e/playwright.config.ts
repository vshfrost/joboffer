import { defineConfig } from "@playwright/test";

import { webUrl } from "./support/stack";

// Стек піднімає scripts/ci.sh e2e (compose: postgres, app, agent, web), тут лише клієнт. Кожен сценарій має власного
// користувача, тож файли йдуть паралельно.
export default defineConfig({
  testDir: "tests",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  workers: 2,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: webUrl(),
    locale: "uk-UA",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { browserName: "chromium" } }],
});
