// A client's project in the browser: chat, panel and package documents.
import * as path from 'node:path';
import { test, expect } from '@playwright/test';
import { allowEmail, createProject, loginAs, uniqueEmail, useScenario } from '../support/app';

const PHOTO = path.join(__dirname, '..', 'fixtures', 'bathroom.jpg');

test('client describes the work and sees the panel fill', async ({ page, request }) => {
  // Given Ana is logged in
  const email = uniqueEmail('ana');
  await allowEmail(request, email);
  await loginAs(page, request, email);
  await useScenario(request, 'bathroom_panel');

  // When Ana creates a project, sees the AI disclosure, and writes "Kupaonica 250 x 180 cm"
  await createProject(page, 'Kupaonica Trešnjevka');
  await expect(page.getByTestId('ai-disclosure')).toBeVisible();
  await page.getByTestId('chat-input').fill('Kupaonica 250 x 180 cm');
  await page.getByTestId('chat-send').click();

  // Then the agent's answer appears in the chat
  await expect(page.locator('[data-testid="chat-message"][data-role="assistant"]').last()).toContainText('Hvala!');

  // And the panel shows the fact "250 cm" stated by client and a package card "Keramičarski radovi"
  const fact = page.locator('[data-testid="project-fact"][data-value="250 cm"]');
  await expect(fact).toBeVisible();
  await expect(fact).toHaveAttribute('data-source', 'stated_by_client');
  await expect(page.getByTestId('package-card').filter({ hasText: 'Keramičarski radovi' })).toBeVisible();
});

test('client adds a photo in the chat', async ({ page, request }) => {
  const email = uniqueEmail('ana');
  await allowEmail(request, email);
  await loginAs(page, request, email);
  await createProject(page, 'Kupaonica');
  await useScenario(request, 'photo_reply');

  // When Ana attaches a JPEG in the chat and sends "Trenutno stanje"
  await page.getByTestId('chat-photo-input').setInputFiles(PHOTO);
  await expect(page.getByTestId('chat-photo-thumb').first()).toBeVisible();
  await page.getByTestId('chat-input').fill('Trenutno stanje');
  await page.getByTestId('chat-send').click();

  // Then the photo appears as a thumbnail in Ana's message, and the agent answers
  const mine = page.locator('[data-testid="chat-message"][data-role="user"]').filter({ hasText: 'Trenutno stanje' });
  const thumb = mine.getByTestId('chat-photo-thumb').first();
  await expect(thumb).toBeVisible();
  // ... and the image has loaded (a broken image would not show the photo)
  await expect
    .poll(() =>
      thumb.evaluate((el) => {
        const img = el instanceof HTMLImageElement ? el : el.querySelector('img');
        return img && img.complete ? img.naturalWidth : 0;
      }),
    )
    .toBeGreaterThan(0);
  await expect(page.locator('[data-testid="chat-message"][data-role="assistant"]').last()).toContainText('Vidim stare pločice.');
});

test('client edits a package and downloads it', async ({ page, request }) => {
  const email = uniqueEmail('ana');
  await allowEmail(request, email);
  await loginAs(page, request, email);
  await createProject(page, 'Stan Trešnjevka');

  // Given Ana's project has the package "Keramičarski radovi" at version 1
  await useScenario(request, 'tiling_package');
  await page.getByTestId('chat-input').fill('Trebam nove pločice u kupaonici.');
  await page.getByTestId('chat-send').click();
  const card = page.getByTestId('package-card').filter({ hasText: 'Keramičarski radovi' });
  await expect(card).toHaveAttribute('data-version', '1');

  // When Ana opens it, edits it in the editor, adds the line "Fuga: siva" and saves
  await card.click();
  await expect(page.getByTestId('package-view')).toHaveAttribute('data-version', '1');
  await page.getByTestId('package-edit').click();
  const editor = page.getByTestId('package-editor');
  await expect(editor).toBeVisible();
  const editable = editor.locator('[contenteditable="true"]').or(editor.and(page.locator('[contenteditable="true"]'))).first();
  await editable.click();
  await page.keyboard.press('ControlOrMeta+End');
  await page.keyboard.press('Enter');
  await page.keyboard.type('Fuga: siva');
  await page.getByTestId('package-save').click();

  // Then the page shows version 2 with "Fuga: siva"
  await expect(page.getByTestId('package-view')).toHaveAttribute('data-version', '2');
  await expect(page.getByTestId('package-content')).toContainText('Fuga: siva');

  // And the PDF button downloads a file named keramicarski-radovi-v2.pdf
  const downloading = page.waitForEvent('download');
  await page.getByTestId('package-download-pdf').click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe('keramicarski-radovi-v2.pdf');
});
