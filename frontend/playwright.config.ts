import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './tests',
  use: {baseURL: 'http://127.0.0.1:5173', channel: 'chrome'},
  workers: 1,
  timeout: 90000,
  expect: {timeout: 15000},
  reporter: 'list',
});
