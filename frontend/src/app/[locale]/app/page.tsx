import { getTranslations } from 'next-intl/server';
import { ProjectList } from '@/components/project-list';
import { serverApi } from '@/lib/api/server';
import { requireUser } from '@/lib/auth';

export default async function AppHome({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const user = await requireUser(locale, '/app');

  if (user.roles.includes('client')) {
    const { data } = await (await serverApi()).GET('/api/projects');
    return (
      <div data-testid="app-home">
        <ProjectList projects={data?.items ?? []} />
      </div>
    );
  }

  const t = await getTranslations('Home');
  return (
    <section data-testid="app-home" className="space-y-2">
      <h1 className="text-page font-extrabold">{user.name ? t('greeting', { name: user.name }) : t('title')}</h1>
      <p className="text-muted-foreground">{t('intro')}</p>
    </section>
  );
}
