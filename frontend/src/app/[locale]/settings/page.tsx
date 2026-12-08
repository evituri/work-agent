import { getTranslations } from 'next-intl/server';
import { SettingsForm } from '@/components/settings-form';
import { requireUser } from '@/lib/auth';

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ saved?: string }> };

export default async function SettingsPage({ params, searchParams }: Props) {
  const { locale } = await params;
  const user = await requireUser(locale, '/settings');
  const { saved } = await searchParams;
  const t = await getTranslations('Settings');

  return (
    <section className="space-y-6">
      <h1 className="text-page font-extrabold">{t('title')}</h1>
      <SettingsForm user={user} saved={saved === '1'} />
    </section>
  );
}
