import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { forwardRef, useImperativeHandle } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { LoginForm } from '@/components/login-form';
import { server } from './msw';
import { renderWithApp } from './render';

// The Turnstile widget loads Cloudflare's script; here it is replaced by one that has a token.
vi.mock('@marsidev/react-turnstile', () => ({
  Turnstile: forwardRef(function FakeTurnstile(_props, ref) {
    useImperativeHandle(ref, () => ({
      getResponse: () => 'captcha-token',
      getResponsePromise: async () => 'captcha-token',
      reset: () => undefined,
    }));
    return <div data-testid="fake-turnstile" />;
  }),
}));

async function submit(email: string) {
  const user = userEvent.setup();
  await user.type(screen.getByTestId('login-email'), email);
  await user.click(screen.getByTestId('login-submit'));
}

describe('LoginForm', () => {
  it('rejects an invalid email without calling the API', async () => {
    const calls = vi.fn();
    server.use(http.post('*/api/auth/magic-link', () => (calls(), HttpResponse.json({ status: 'accepted' }, { status: 202 }))));
    renderWithApp(<LoginForm siteKey="key" />);

    await submit('not-an-email');

    expect(await screen.findByTestId('login-email-error')).toHaveAttribute('data-code', 'invalid_email');
    expect(calls).not.toHaveBeenCalled();
  });

  it('sends email, page language, captcha token and next, then shows the neutral message', async () => {
    let body: unknown;
    server.use(
      http.post('*/api/auth/magic-link', async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ status: 'accepted' }, { status: 202 });
      }),
    );
    renderWithApp(<LoginForm siteKey="key" next="/hr/settings" />);

    await submit('  Ana@Example.com ');

    expect(await screen.findByTestId('login-email-sent')).toBeVisible();
    expect(body).toEqual({ email: 'Ana@Example.com', locale: 'hr', captcha_token: 'captcha-token', next: '/hr/settings' });
  });

  it.each(['rate_limited', 'captcha_failed'])('shows the %s error from the API', async (code) => {
    server.use(
      http.post('*/api/auth/magic-link', () =>
        HttpResponse.json({ error: { code, message: 'x', details: {} } }, { status: code === 'rate_limited' ? 429 : 400 }),
      ),
    );
    renderWithApp(<LoginForm siteKey="key" />);

    await submit('ana@example.com');

    await waitFor(() => expect(screen.getByTestId('login-email-error')).toHaveAttribute('data-code', code));
    expect(screen.queryByTestId('login-email-sent')).not.toBeInTheDocument();
  });
});
