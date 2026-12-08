import { redirect } from 'next/navigation';
import { getTranslations } from 'next-intl/server';
import { LoginForm } from '@/components/login-form';
import { getMe } from '@/lib/api/server';
import { safeNext } from '@/lib/next-path';

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ next?: string | string[] }> };

export default async function LoginPage({ params, searchParams }: Props) {
  const { locale } = await params;
  if (await getMe()) redirect(`/${locale}/app`);
  const { next } = await searchParams;
  const t = await getTranslations('Login');

  return (
    <section className="mx-auto max-w-sm space-y-6 py-8">
      <div className="space-y-2">
        <h1 className="text-page font-extrabold">{t('title')}</h1>
        <p className="text-secondary text-muted-foreground">{t('intro')}</p>
      </div>
      <LoginForm next={safeNext(next)} siteKey={process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ?? ''} />
    </section>
  );
}
