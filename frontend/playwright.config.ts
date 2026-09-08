import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";

const edge = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
export default defineConfig({
  testDir: "./tests",
  timeout: 60000,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5174",
    permissions: ["microphone"],
    launchOptions: {
      ...(existsSync(edge) ? { executablePath: edge } : {}),
      args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
    },
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: process.platform === "win32" ? '..\\backend\\.venv\\Scripts\\python.exe ..\\backend\\tests\\browser_server.py' : '../backend/.venv/bin/python ../backend/tests/browser_server.py',
      url: "http://127.0.0.1:8001/health", timeout: 30000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5174 --strictPort",
      url: "http://127.0.0.1:5174", timeout: 30000,
      env: { VITE_API_URL: "http://127.0.0.1:8001/api" },
    },
  ],
});
