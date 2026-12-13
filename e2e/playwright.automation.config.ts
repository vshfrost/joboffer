import { defineConfig } from "@playwright/test";

// Сценарій автоматизації (n8n + фейковий Telegram): без браузера й веба. Стек піднімає scripts/ci.sh automation.
export default defineConfig({
  testDir: "automation",
  timeout: 90_000,
  expect: { timeout: 10_000 },
  workers: 1,
  retries: 0,
  reporter: [["list"]],
});
