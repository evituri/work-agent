// Component tests (Vitest + Testing Library + MSW), in frontend/tests/. Paths below are relative
// to this folder; the test stack mounts it at ./tests in the frontend project.
import path from 'node:path';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { '@': path.resolve(__dirname, '../src') } },
  test: {
    root: __dirname,
    environment: 'jsdom',
    environmentOptions: { jsdom: { url: 'http://localhost:3000/hr/login' } },
    setupFiles: [path.resolve(__dirname, 'setup.ts')],
    include: ['**/*.test.{ts,tsx}'],
    server: { deps: { inline: ['next-intl'] } },
  },
});
