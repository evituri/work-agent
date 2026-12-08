import { redirect } from 'next/navigation';
import { getTranslations } from 'next-intl/server';
import { Button } from '@/components/ui/button';
import { Link } from '@/i18n/navigation';
import { getMe } from '@/lib/api/server';

export default async function LandingPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  if (await getMe()) redirect(`/${locale}/app`);
  const t = await getTranslations('Landing');

  return (
    <section data-testid="landing" className="max-w-2xl space-y-6 py-8">
      <h1 className="text-page font-extrabold">{t('title')}</h1>
      <p className="text-muted-foreground">{t('intro')}</p>
      <Button asChild size="lg">
        <Link href="/login" data-testid="landing-login">
          {t('login')}
        </Link>
      </Button>
    </section>
  );
}
