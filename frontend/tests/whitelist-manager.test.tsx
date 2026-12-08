import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { WhitelistManager, splitAddresses } from '@/components/whitelist-manager';
import { server } from './msw';
import { renderWithApp } from './render';

const entry = (email: string, hasAccount: boolean) => ({
  email,
  added_at: '2026-11-21T10:00:00Z',
  added_by: 'admin@example.com',
  has_account: hasAccount,
});

describe('splitAddresses', () => {
  it('splits on new lines, commas and spaces', () => {
    expect(splitAddresses('a@x.test, b@x.test\nc@x.test  d@x.test\n')).toEqual(['a@x.test', 'b@x.test', 'c@x.test', 'd@x.test']);
  });
});

describe('WhitelistManager', () => {
  it('lists addresses with whether they have an account', async () => {
    server.use(http.get('*/api/admin/whitelist', () => HttpResponse.json({ items: [entry('ana@example.com', true), entry('ivan@example.com', false)] })));
    renderWithApp(<WhitelistManager />);

    const rows = await screen.findAllByTestId('whitelist-row');
    expect(rows.map((r) => [r.dataset.email, r.dataset.hasAccount])).toEqual([
      ['ana@example.com', 'true'],
      ['ivan@example.com', 'false'],
    ]);
  });

  it('shows one error per invalid address and adds nothing', async () => {
    let sent: unknown;
    server.use(
      http.get('*/api/admin/whitelist', () => HttpResponse.json({ items: [] })),
      http.post('*/api/admin/whitelist', async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(
          { error: { code: 'validation_error', message: 'x', details: { fields: [{ field: 'emails[1]', code: 'invalid_email' }] } } },
          { status: 422 },
        );
      }),
    );
    renderWithApp(<WhitelistManager />);
    const user = userEvent.setup();

    await user.type(screen.getByTestId('whitelist-input'), 'ana@example.com, not-an-email');
    await user.click(screen.getByTestId('whitelist-add'));

    const error = await screen.findByTestId('whitelist-error');
    expect(error).toHaveAttribute('data-code', 'invalid_email');
    expect(error).toHaveAttribute('data-email', 'not-an-email');
    expect(sent).toEqual({ emails: ['ana@example.com', 'not-an-email'] });
    expect(within(screen.getByTestId('whitelist-table')).queryAllByTestId('whitelist-row')).toHaveLength(0);
  });

  it('adds addresses and reloads the list', async () => {
    let items = [entry('ana@example.com', false)];
    server.use(
      http.get('*/api/admin/whitelist', () => HttpResponse.json({ items })),
      http.post('*/api/admin/whitelist', () => {
        items = [...items, entry('marko@example.com', false)];
        return HttpResponse.json({ added: ['marko@example.com'], already_listed: [] });
      }),
    );
    renderWithApp(<WhitelistManager />);
    const user = userEvent.setup();
    await screen.findAllByTestId('whitelist-row');

    await user.type(screen.getByTestId('whitelist-input'), 'marko@example.com');
    await user.click(screen.getByTestId('whitelist-add'));

    expect(await screen.findByText('marko@example.com')).toBeInTheDocument();
    expect(screen.getByTestId('whitelist-input')).toHaveValue('');
  });
});
