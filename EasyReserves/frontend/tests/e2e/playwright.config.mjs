import { defineConfig } from '@playwright/test';

// E2E con Chromium contra el entorno local (backend/local.py sobre moto + frontend estatico). Nunca contra AWS real.
export default defineConfig({
  testDir: '.',
  testMatch: '*.spec.mjs',
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: { baseURL: 'http://127.0.0.1:8000', trace: 'retain-on-failure' },
  webServer: {
    command: 'python3 local.py',
    cwd: '../../../backend',
    url: 'http://127.0.0.1:8000/config.js',
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
    env: { PORT: '8000' },
  },
});
