import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { hasLocale, NextIntlClientProvider } from 'next-intl';
import { getTranslations, setRequestLocale } from 'next-intl/server';
import type { ReactNode } from 'react';
import { AppHeader } from '@/components/app-header';
import { Providers } from '@/components/providers';
import { routing } from '@/i18n/routing';
import { getMe } from '@/lib/api/server';

type Props = { children: ReactNode; params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Omit<Props, 'children'>): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: 'Common' });
  return { title: t('appName') };
}

export default async function LocaleLayout({ children, params }: Props) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const user = await getMe();

  return (
    <html lang={locale}>
      <body>
        <NextIntlClientProvider>
          <Providers>
            <AppHeader user={user} />
            <main className="mx-auto w-full max-w-page px-4 pt-3 pb-7 md:px-7">{children}</main>
          </Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
