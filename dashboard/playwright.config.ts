import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  timeout: 100000,
  workers: 1,
  outputDir: "../dist/browser-results",
  expect: { timeout: 15000 },
  use: {
    baseURL: "http://127.0.0.1:8766",
    browserName: "chromium",
    channel: "chrome",
    headless: true,
  },
});
