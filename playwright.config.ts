import { defineConfig } from "@playwright/test";

const BACKEND_PORT = "8001";
const WEB_PORT = "5174";
const WEB_URL = `http://localhost:${WEB_PORT}`;

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: WEB_URL },
  webServer: [
    {
      command: `uv run -m uvicorn backend.main:app --port ${BACKEND_PORT}`,
      url: `http://127.0.0.1:${BACKEND_PORT}/api/health`,
      reuseExistingServer: false,
    },
    {
      command: `npx vite web --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: WEB_URL,
      env: { BACKEND_PORT },
      reuseExistingServer: false,
    },
  ],
});
