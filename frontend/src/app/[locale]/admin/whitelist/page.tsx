import { getTranslations } from 'next-intl/server';
import { Forbidden } from '@/components/forbidden';
import { WhitelistManager } from '@/components/whitelist-manager';
import { Link } from '@/i18n/navigation';
import { requireUser } from '@/lib/auth';

export default async function WhitelistPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const user = await requireUser(locale, '/admin/whitelist');
  if (!user.roles.includes('admin')) return <Forbidden />;
  const t = await getTranslations('Whitelist');

  return (
    <section className="space-y-6">
      <div className="space-y-2">
        <Link href="/admin" className="text-secondary text-muted-foreground hover:underline">
          ← {t('back')}
        </Link>
        <h1 className="text-page font-extrabold">{t('title')}</h1>
        <p className="text-secondary text-muted-foreground">{t('intro')}</p>
      </div>
      <WhitelistManager />
    </section>
  );
}
