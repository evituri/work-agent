import { getTranslations } from 'next-intl/server';
import { NewProjectForm } from '@/components/new-project-form';
import { requireUser } from '@/lib/auth';

export default async function NewProjectPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const user = await requireUser(locale, '/projects/new');
  if (!user.roles.includes('client')) {
    const t = await getTranslations('NewProject');
    return (
      <p data-testid="forbidden" data-code="forbidden" className="rounded-card bg-surface p-6">
        {t('onlyClients')}
      </p>
    );
  }
  return (
    <div className="flex justify-center py-6 md:py-10">
      <NewProjectForm />
    </div>
  );
}
