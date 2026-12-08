// Waits until the test stack answers, and forgets any admin session from an earlier run.
import * as fs from 'node:fs';
import { ADMIN_STATE_FILE, BASE_URL, MAILPIT_URL } from './app';

async function waitFor(url: string, what: string, timeoutMs = 300_000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  let last = '';
  while (Date.now() < deadline) {
    try {
      const r = await fetch(url);
      if (r.status < 500) return;
      last = `HTTP ${r.status}`;
    } catch (e) {
      last = String(e);
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error(`${what} at ${url} did not answer within ${timeoutMs / 1000}s (${last})`);
}

export default async function globalSetup(): Promise<void> {
  fs.rmSync(ADMIN_STATE_FILE, { force: true });
  await waitFor(`${MAILPIT_URL}/api/v1/messages?limit=1`, 'Mailpit');
  await waitFor(`${BASE_URL}/api/health`, 'Backend through the frontend proxy');
  await waitFor(`${BASE_URL}/hr/login`, 'Frontend');
}
