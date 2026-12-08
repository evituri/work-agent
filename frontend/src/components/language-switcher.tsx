'use client';

import { Globe } from 'lucide-react';
import { useLocale, useTranslations } from 'next-intl';
import { Button } from '@/components/ui/button';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { api } from '@/lib/api/client';
import { pathWithLocale, setLocaleCookie } from '@/lib/locale';
import { locales, type Locale } from '@/i18n/routing';

export function LanguageSwitcher({ loggedIn }: { loggedIn: boolean }) {
  const t = useTranslations('Header');
  const current = useLocale();

  async function choose(locale: Locale) {
    setLocaleCookie(locale);
    // A logged-in user's language is saved too, so emails follow it.
    if (loggedIn) await api.PATCH('/api/me', { body: { locale } });
    const { pathname, search } = window.location;
    window.location.assign(pathWithLocale(pathname, locale) + search);
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="sm" data-testid="language-switcher" aria-label={t('language')}>
          <Globe />
          {current.toUpperCase()}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {locales.map((locale) => (
          <DropdownMenuItem key={locale} data-testid={`language-option-${locale}`} lang={locale} onSelect={() => choose(locale)}>
            {t(`languages.${locale}`)}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
