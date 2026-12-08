// Switching the language in the browser.
import { test, expect } from '@playwright/test';
import { allowEmail, lastEmail, loginAs, uniqueEmail } from '../support/app';

test('switch language before logging in', async ({ page }) => {
  // Given a visitor is on /hr/login
  await page.goto('/hr/login');

  // When she switches the language to English
  await page.getByTestId('language-switcher').click();
  await page.getByTestId('language-option-en').click();

  // Then she is on /en/login and the page is in English
  await expect(page).toHaveURL(/\/en\/login$/);
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');

  // And opening / later takes her to /en
  await page.goto('/');
  await expect(page).toHaveURL(/\/en\/?$/);
});

test('switch language after logging in', async ({ page, request }) => {
  // Given a user is logged in on /hr/app
  const email = uniqueEmail('ana');
  await allowEmail(request, email);
  await loginAs(page, request, email, 'hr');
  await expect(page).toHaveURL(/\/hr\/app$/);

  // When she switches the language to English
  await page.getByTestId('language-switcher').click();
  await page.getByTestId('language-option-en').click();

  // Then she is on /en/app
  await expect(page).toHaveURL(/\/en\/app$/);

  // And the next login email she asks for is in English
  // She logs out and asks for a link on the Croatian login page, so an English email can
  // only come from the language the switch saved, not from the page she asked on.
  await page.getByTestId('user-menu').getByTestId('logout-button').click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto('/hr/login');
  await expect(page.locator('html')).toHaveAttribute('lang', 'hr');
  const since = new Date();
  await page.getByTestId('login-email').fill(email);
  await page.getByTestId('login-submit').click();
  await expect(page.getByTestId('login-email-sent')).toBeVisible();
  const mail = await lastEmail(request, email, { since });
  expect(mail.language).toBe('en');
});
