import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

const BACKEND_PORT = "8001";
const WEB_PORT = "5174";
const WEB_URL = `http://localhost:${WEB_PORT}`;

// The tests run in another process, and get these from this one.
const MADE_UP = {
  INDIA_BHARAT_DB: join(tmpdir(), `india-bharat-e2e-${String(process.pid)}.db`),
  INDIA_BHARAT_NOW: "2027-01-11T10:00:00+05:30",
  AGENT_API_KEY: "a-made-up-agent-key",
  DESK_PASSCODE: "a-made-up-passcode",
  LIVEKIT_URL: "ws://127.0.0.1:9",
  LIVEKIT_API_KEY: "made-up",
  LIVEKIT_API_SECRET: "a-made-up-test-key-of-32-letters",
};
if (!process.env.TEST_WORKER_INDEX) Object.assign(process.env, MADE_UP);

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  workers: 1,
  use: {
    baseURL: WEB_URL,
    launchOptions: {
      args: [
        "--use-fake-device-for-media-stream",
        "--use-fake-ui-for-media-stream",
      ],
    },
  },
  webServer: [
    {
      command: "uv run -m backend.tests.serve",
      url: `http://127.0.0.1:${BACKEND_PORT}/api/health`,
      env: { ...MADE_UP, BACKEND_PORT },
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
