// Playwright helpers: uniqueEmail, lastEmail, loginAs, allowEmail, useScenario, createProject.
// The database is not reset between browser tests, so every test uses its own addresses.
import { APIRequestContext, Page, expect, request as playwrightRequest } from '@playwright/test';
import { randomBytes } from 'node:crypto';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';

export const BASE_URL = process.env.E2E_BASE_URL ?? 'http://frontend:3000';
export const MAILPIT_URL = (process.env.MAILPIT_URL ?? 'http://mailpit:8025').replace(/\/$/, '');
export const LLM_MOCK_URL = (process.env.LLM_MOCK_URL ?? 'http://llm-mock:9000').replace(/\/$/, '');
export const ADMIN_EMAIL = 'admin@example.com';
// Cloudflare's dummy token; the test secret key accepts it.
const CAPTCHA_TEST_TOKEN = 'XXXX.DUMMY.TOKEN.XXXX';
// The admin's session, kept for the whole run so allowEmail logs the admin in only once
// (login links are rate-limited per address).
export const ADMIN_STATE_FILE = path.join(os.tmpdir(), 'e2e-admin-session.json');

export interface Email {
  to: string[];
  subject: string;
  text: string;
  language: string | null;
  links: string[];
  sent_at: string;
}

interface MailpitAddress {
  Address: string;
}
interface MailpitSummary {
  ID: string;
  To: MailpitAddress[] | null;
  Created: string;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** 'ana' -> 'ana-<random>@example.com' */
export function uniqueEmail(name: string): string {
  return `${name}-${randomBytes(5).toString('hex')}@example.com`;
}

async function summaries(request: APIRequestContext): Promise<MailpitSummary[]> {
  const r = await request.get(`${MAILPIT_URL}/api/v1/messages?start=0&limit=10000`);
  expect(r.status(), 'Mailpit message list').toBe(200);
  return ((await r.json()).messages ?? []) as MailpitSummary[];
}

function isTo(summary: MailpitSummary, to: string): boolean {
  const wanted = to.trim().toLowerCase();
  return (summary.To ?? []).some((a) => (a.Address ?? '').trim().toLowerCase() === wanted);
}

function linksIn(text: string, html: string): string[] {
  const found: string[] = [];
  for (const m of (text ?? '').matchAll(/https?:\/\/[^\s<>"'\]]+/g)) found.push(m[0].replace(/[.,;:!?)]+$/, ''));
  for (const m of (html ?? '').matchAll(/href\s*=\s*["']([^"']+)["']/gi)) {
    const href = m[1].replace(/&amp;/g, '&').trim();
    if (/^https?:\/\//.test(href)) found.push(href);
  }
  return [...new Set(found)];
}

async function toEmail(request: APIRequestContext, summary: MailpitSummary): Promise<Email> {
  const detail = await request.get(`${MAILPIT_URL}/api/v1/message/${summary.ID}`);
  expect(detail.status(), 'Mailpit message').toBe(200);
  const d = await detail.json();
  const headers = await request.get(`${MAILPIT_URL}/api/v1/message/${summary.ID}/headers`);
  expect(headers.status(), 'Mailpit message headers').toBe(200);
  const h = (await headers.json()) as Record<string, string[]>;
  const languageKey = Object.keys(h).find((k) => k.toLowerCase() === 'content-language');
  return {
    to: ((d.To ?? []) as MailpitAddress[]).map((a) => a.Address.toLowerCase()),
    subject: d.Subject ?? '',
    text: d.Text ?? '',
    language: languageKey ? h[languageKey][0].trim() : null,
    links: linksIn(d.Text ?? '', d.HTML ?? ''),
    sent_at: summary.Created,
  };
}

/**
 * Newest email from Mailpit for that address, same fields as the pytest `outbox`.
 * Waits for it to arrive. With `since`, only an email that arrived after that moment counts.
 */
export async function lastEmail(
  request: APIRequestContext,
  to: string,
  options: { since?: Date; timeoutMs?: number } = {},
): Promise<Email> {
  const deadline = Date.now() + (options.timeoutMs ?? 20_000);
  while (true) {
    const found = (await summaries(request)).filter(
      (s) => isTo(s, to) && (!options.since || new Date(s.Created).getTime() >= options.since.getTime()),
    );
    if (found.length > 0) return toEmail(request, found[0]); // Mailpit lists newest first
    if (Date.now() > deadline) {
      throw new Error(`No email for ${to}${options.since ? ` after ${options.since.toISOString()}` : ''} arrived in Mailpit`);
    }
    await sleep(250);
  }
}

/** Logs in through the login page and the real email link. */
export async function loginAs(page: Page, request: APIRequestContext, email: string, locale = 'hr'): Promise<void> {
  const since = new Date();
  await page.goto(`/${locale}/login`);
  await page.getByTestId('login-email').fill(email);
  await page.getByTestId('login-submit').click();
  await expect(page.getByTestId('login-email-sent')).toBeVisible();
  const mail = await lastEmail(request, email, { since });
  expect(mail.links.length, `login email for ${email} has a link`).toBeGreaterThan(0);
  await page.goto(mail.links[0]);
  await page.waitForURL((url) => !url.pathname.includes('/auth/verify'));
}

async function adminRequestContext(): Promise<APIRequestContext> {
  if (fs.existsSync(ADMIN_STATE_FILE)) {
    const ctx = await playwrightRequest.newContext({ baseURL: BASE_URL, storageState: ADMIN_STATE_FILE });
    if ((await ctx.get('/api/me')).status() === 200) return ctx;
    await ctx.dispose();
  }
  const ctx = await playwrightRequest.newContext({ baseURL: BASE_URL });
  const since = new Date();
  const r = await ctx.post('/api/auth/magic-link', {
    data: { email: ADMIN_EMAIL, locale: 'hr', captcha_token: CAPTCHA_TEST_TOKEN },
  });
  expect(r.status(), `admin login link request: ${await r.text()}`).toBe(202);
  const mail = await lastEmail(ctx, ADMIN_EMAIL, { since });
  const token = new URL(mail.links[0]).searchParams.get('token');
  const v = await ctx.post('/api/auth/verify', { data: { token } });
  expect(v.status(), `admin login: ${await v.text()}`).toBe(200);
  await ctx.storageState({ path: ADMIN_STATE_FILE });
  return ctx;
}

/** Adds the address to the whitelist through the admin API (as admin@example.com, logged in with a real link). */
export async function allowEmail(request: APIRequestContext, email: string): Promise<void> {
  void request; // the admin uses its own request context, so the caller's cookies are untouched
  const admin = await adminRequestContext();
  try {
    const r = await admin.post('/api/admin/whitelist', { data: { emails: [email] } });
    expect(r.status(), `whitelisting ${email}: ${await r.text()}`).toBe(200);
  } finally {
    await admin.dispose();
  }
}

/** Sets the fake AI server's scenario (backend/tests/fixtures/llm/<name>.yaml). */
export async function useScenario(request: APIRequestContext, name: string): Promise<void> {
  const r = await request.put(`${LLM_MOCK_URL}/_mock/scenario`, { data: { name } });
  expect(r.status(), `useScenario(${name}): ${await r.text()}`).toBe(200);
}

/**
 * Creates a project through the "new project" page and waits for its page; returns the project id.
 * The browser must be logged in as a client.
 */
export async function createProject(page: Page, title: string, locale = 'hr'): Promise<string> {
  await page.goto(`/${locale}/projects/new`);
  await page.getByTestId('project-title').fill(title);
  await page.getByTestId('project-create').click();
  const projectPage = new RegExp(`/${locale}/projects/([^/?#]+)$`);
  await page.waitForURL((url) => projectPage.test(url.pathname) && !url.pathname.endsWith('/projects/new'));
  const id = projectPage.exec(new URL(page.url()).pathname)?.[1];
  expect(id, `the project page URL ${page.url()} has an id`).toBeTruthy();
  return id as string;
}
