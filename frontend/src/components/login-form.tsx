'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import { Turnstile, type TurnstileInstance } from '@marsidev/react-turnstile';
import { MailCheck } from 'lucide-react';
import { useLocale, useTranslations } from 'next-intl';
import { useRef, useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { api, errorCode, fieldErrors } from '@/lib/api/client';
import type { Locale } from '@/i18n/routing';

const schema = z.object({ email: z.string().trim().pipe(z.email({ error: 'invalid_email' })) });
type Values = z.infer<typeof schema>;

const CAPTCHA_TIMEOUT_MS = 60_000;

export function LoginForm({ next, siteKey }: { next?: string; siteKey: string }) {
  const t = useTranslations('Login');
  const tErrors = useTranslations('Errors');
  const locale = useLocale() as Locale;
  const captcha = useRef<TurnstileInstance>(null);
  const [sent, setSent] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: '' } });

  async function onSubmit({ email }: Values) {
    setServerError(null);
    let token: string | undefined;
    try {
      // Submitting waits for the widget's token.
      token = (captcha.current?.getResponse() || (await captcha.current?.getResponsePromise(CAPTCHA_TIMEOUT_MS))) ?? undefined;
    } catch {
      token = undefined;
    }
    const { error, response } = await api.POST('/api/auth/magic-link', {
      body: { email, locale, captcha_token: token ?? null, next: next ?? null },
    });
    // A Turnstile token is valid once; get a fresh one for the next request.
    captcha.current?.reset();
    if (response.ok) {
      setSent(true);
      return;
    }
    const field = fieldErrors(error).find((f) => f.field === 'email');
    setServerError(field ? field.code : errorCode(error));
  }

  const code = form.formState.errors.email?.message ?? serverError;
  const submitting = form.formState.isSubmitting;

  if (sent) {
    return (
      <div data-testid="login-email-sent" role="status" className="flex items-start gap-3 rounded-card bg-surface p-4">
        <MailCheck className="mt-0.5 size-5 shrink-0" />
        <p className="text-secondary">{t('sent')}</p>
      </div>
    );
  }

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="space-y-4">
      <div className="space-y-2">
        <Label htmlFor="login-email">{t('email')}</Label>
        <Input
          id="login-email"
          data-testid="login-email"
          type="email"
          autoComplete="email"
          placeholder={t('emailPlaceholder')}
          aria-invalid={code ? true : undefined}
          aria-describedby={code ? 'login-email-error' : undefined}
          {...form.register('email')}
        />
        {code && (
          <p id="login-email-error" data-testid="login-email-error" data-code={code} role="alert" className="text-secondary text-destructive">
            {tErrors.has(code) ? tErrors(code) : tErrors('unknown_error')}
          </p>
        )}
      </div>
      <div data-testid="login-captcha" aria-label={t('captcha')}>
        <Turnstile ref={captcha} siteKey={siteKey} options={{ language: locale, size: 'flexible' }} />
      </div>
      <Button type="submit" data-testid="login-submit" disabled={submitting} className="w-full">
        {submitting ? t('sending') : t('submit')}
      </Button>
    </form>
  );
}
