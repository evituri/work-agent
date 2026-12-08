// The admin page in the browser.
import { test, expect } from '@playwright/test';
import { ADMIN_EMAIL, allowEmail, loginAs, uniqueEmail } from '../support/app';

test('only the admin can open the admin page', async ({ page, browser, request, baseURL }) => {
  // Given a client has logged in at least once
  const clientEmail = uniqueEmail('klijent');
  await allowEmail(request, clientEmail);
  await loginAs(page, request, clientEmail);

  // When the client opens /hr/admin ...
  await page.goto('/hr/admin');

  // Then the client sees `forbidden`
  await expect(page.getByTestId('forbidden')).toBeVisible();

  // ... and then the admin does
  const adminContext = await browser.newContext({ baseURL });
  try {
    const adminPage = await adminContext.newPage();
    await loginAs(adminPage, request, ADMIN_EMAIL);
    await adminPage.goto('/hr/admin');

    // And the admin sees the user table, which includes the client
    const table = adminPage.getByTestId('admin-users-table');
    await expect(table).toBeVisible();
    await expect(table.locator(`[data-testid="admin-user-row"][data-email="${clientEmail}"]`)).toHaveCount(1);
  } finally {
    await adminContext.close();
  }
});

test('the admin whitelists someone in the admin page, who can then register', async ({
  page,
  browser,
  request,
  baseURL,
}) => {
  // Given the admin is logged in
  await loginAs(page, request, ADMIN_EMAIL);

  // When she opens /hr/admin/whitelist, adds a new address, ...
  const email = uniqueEmail('novi');
  await page.goto('/hr/admin/whitelist');
  await page.getByTestId('whitelist-input').fill(email);
  await page.getByTestId('whitelist-add').click();

  // Then the address appears in the whitelist table, first without an account
  const row = page.getByTestId('whitelist-table').locator(`[data-testid="whitelist-row"][data-email="${email}"]`);
  await expect(row).toHaveCount(1);
  await expect(row).toHaveAttribute('data-has-account', 'false');

  // ... and that person logs in with the email link
  const personContext = await browser.newContext({ baseURL });
  try {
    const personPage = await personContext.newPage();
    await loginAs(personPage, request, email);

    // And the person ends up on /hr/app
    await expect(personPage).toHaveURL(/\/hr\/app$/);
  } finally {
    await personContext.close();
  }

  // And after the admin reloads the whitelist page, that address shows it has an account
  await page.reload();
  await expect(row).toHaveCount(1);
  await expect(row).toHaveAttribute('data-has-account', 'true');
});
