'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { NativeSelect } from '@/components/ui/native-select';
import { api, errorCode, fieldErrors, type User } from '@/lib/api/client';
import { pathWithLocale, setLocaleCookie } from '@/lib/locale';
import { locales } from '@/i18n/routing';

const schema = z.object({
  name: z.string().trim().max(100, { error: 'too_long' }),
  locale: z.enum(locales),
});
type Values = z.infer<typeof schema>;

export function SettingsForm({ user, saved: savedBefore }: { user: User; saved?: boolean }) {
  const t = useTranslations('Settings');
  const tHeader = useTranslations('Header');
  const tErrors = useTranslations('Errors');
  const current = useLocale();
  const [saved, setSaved] = useState(Boolean(savedBefore));
  const [serverError, setServerError] = useState<string | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { name: user.name ?? '', locale: user.locale },
  });

  async function onSubmit(values: Values) {
    setSaved(false);
    setServerError(null);
    const { data, error } = await api.PATCH('/api/me', { body: { name: values.name || null, locale: values.locale } });
    if (!data) {
      const field = fieldErrors(error)[0];
      setServerError(field ? field.code : errorCode(error));
      return;
    }
    if (data.locale !== current) {
      // A new language moves the page to the new prefix.
      setLocaleCookie(data.locale);
      window.location.assign(`${pathWithLocale(window.location.pathname, data.locale)}?saved=1`);
      return;
    }
    setSaved(true);
  }

  const code = form.formState.errors.name?.message ?? serverError;

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="max-w-md space-y-4">
      <div className="space-y-2">
        <Label htmlFor="settings-name">{t('name')}</Label>
        <Input id="settings-name" data-testid="settings-name" autoComplete="name" aria-invalid={code ? true : undefined} {...form.register('name')} />
        {code && (
          <p data-testid="settings-error" data-code={code} role="alert" className="text-secondary text-destructive">
            {tErrors.has(code) ? tErrors(code) : tErrors('unknown_error')}
          </p>
        )}
      </div>
      <div className="space-y-2">
        <Label htmlFor="settings-language">{t('language')}</Label>
        <NativeSelect id="settings-language" data-testid="settings-language" {...form.register('locale')}>
          {locales.map((locale) => (
            <option key={locale} value={locale}>
              {tHeader(`languages.${locale}`)}
            </option>
          ))}
        </NativeSelect>
      </div>
      <Button type="submit" data-testid="settings-save" disabled={form.formState.isSubmitting}>
        {form.formState.isSubmitting ? t('saving') : t('save')}
      </Button>
      {saved && (
        <p data-testid="settings-saved" role="status" className="text-secondary text-muted-foreground">
          {t('saved')}
        </p>
      )}
    </form>
  );
}
