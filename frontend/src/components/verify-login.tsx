'use client';

import { useTranslations } from 'next-intl';
import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Link } from '@/i18n/navigation';
import { api, errorCode } from '@/lib/api/client';
import { setLocaleCookie } from '@/lib/locale';
import { safeNext } from '@/lib/next-path';

export function VerifyLogin({ token, next }: { token?: string; next?: string }) {
  const t = useTranslations('Verify');
  const tErrors = useTranslations('Errors');
  const [error, setError] = useState<string | null>(token ? null : 'token_invalid');
  // A link works once: never send it twice (e.g. when React re-runs effects in development).
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    api.POST('/api/auth/verify', { body: { token } }).then(({ data, error }) => {
      if (!data) {
        setError(errorCode(error));
        return;
      }
      setLocaleCookie(data.locale);
      // A full page load, so every server component sees the new session.
      window.location.replace(safeNext(next) ?? `/${data.locale}/app`);
    });
  }, [token, next]);

  if (!error) {
    return (
      <p role="status" className="text-secondary text-muted-foreground">
        {t('checking')}
      </p>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t('failed')}</h1>
      <p data-testid="verify-error" data-code={error} role="alert" className="text-secondary text-destructive">
        {tErrors.has(error) ? tErrors(error) : tErrors('unknown_error')}
      </p>
      <Button asChild variant="outline">
        <Link href="/login" data-testid="verify-back-to-login">
          {t('backToLogin')}
        </Link>
      </Button>
    </div>
  );
}
