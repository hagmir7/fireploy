import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/browser",
  fullyParallel: true,
  workers: 2,
  timeout: 45_000,
  use: { baseURL: "http://127.0.0.1:3137", trace: "retain-on-failure" },
  webServer: {
    command: "npm run dev:demo -- --hostname 127.0.0.1 --port 3137",
    url: "http://127.0.0.1:3137/dashboard",
    reuseExistingServer: false,
    gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
    timeout: 120_000,
  },
});
