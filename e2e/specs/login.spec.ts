// Logging in and out in the browser.
import { APIRequestContext, test, expect } from '@playwright/test';
import { MAILPIT_URL, allowEmail, lastEmail, uniqueEmail } from '../support/app';

/**
 * How many emails Mailpit holds in total, to any address. Waits until the count has stayed
 * the same for a moment, so a "no email is sent" check is not made before a late email lands.
 */
async function mailpitTotal(request: APIRequestContext): Promise<number> {
  const total = async () => {
    const r = await request.get(`${MAILPIT_URL}/api/v1/messages?start=0&limit=1`);
    expect(r.status(), 'Mailpit message list').toBe(200);
    const count = (await r.json()).total;
    expect(typeof count, 'Mailpit reports a total message count').toBe('number');
    return count as number;
  };
  let previous = await total();
  for (let i = 0; i < 30; i++) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    const current = await total();
    if (current === previous) return current;
    previous = current;
  }
  return previous;
}

test('log in with an email link and log out', async ({ page, request }) => {
  // Given her email is on the whitelist
  const email = uniqueEmail('ana');
  await allowEmail(request, email);

  // When a new user enters her email on /hr/login, opens the link from the email, ...
  const since = new Date();
  await page.goto('/hr/login');
  await page.getByTestId('login-email').fill(email);
  await page.getByTestId('login-submit').click();
  await expect(page.getByTestId('login-email-sent')).toBeVisible();
  const mail = await lastEmail(request, email, { since });
  await page.goto(mail.links[0]);

  // Then after the link she is on /hr/app, the page is in Croatian and shows her email
  await expect(page).toHaveURL(/\/hr\/app$/);
  await expect(page.locator('html')).toHaveAttribute('lang', 'hr');
  await expect(page.getByTestId('user-menu').getByTestId('user-email')).toHaveText(email);

  // ... then logs out
  await page.getByTestId('user-menu').getByTestId('logout-button').click();

  // And after logout she is on /hr/login
  await expect(page).toHaveURL(/\/hr\/login$/);
});

test('a logged-out user is sent back to the page they wanted', async ({ page, request }) => {
  const email = uniqueEmail('ana');
  await allowEmail(request, email); // so that she can log in

  // When a logged-out user opens /hr/settings, then logs in with the email link
  const since = new Date();
  await page.goto('/hr/settings');
  await page.getByTestId('login-email').fill(email);
  await page.getByTestId('login-submit').click();
  await expect(page.getByTestId('login-email-sent')).toBeVisible();
  const mail = await lastEmail(request, email, { since });
  await page.goto(mail.links[0]);

  // Then she ends up on /hr/settings
  await expect(page).toHaveURL(/\/hr\/settings$/);
});

test('the login page shows an error for an invalid email', async ({ page, request }) => {
  const before = await mailpitTotal(request);

  // When a visitor enters "not-an-email" on /hr/login and submits
  await page.goto('/hr/login');
  await page.getByTestId('login-email').fill('not-an-email');
  await page.getByTestId('login-submit').click();

  // Then the page shows the invalid_email error ...
  await expect(page.getByTestId('login-email-error')).toHaveAttribute('data-code', 'invalid_email');

  // ... and no email is sent
  expect(await mailpitTotal(request)).toBe(before);
});
