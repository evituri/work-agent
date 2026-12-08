import { getTranslations } from 'next-intl/server';

export async function Forbidden() {
  const t = await getTranslations('Forbidden');
  return (
    <div data-testid="forbidden" data-code="forbidden" className="rounded-card bg-surface p-6">
      <h1 className="text-section font-extrabold">{t('title')}</h1>
      <p className="mt-2 text-secondary text-muted-foreground">{t('text')}</p>
    </div>
  );
}
