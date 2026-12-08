import { getTranslations } from 'next-intl/server';

export default async function NotFound() {
  const t = await getTranslations('Errors');
  return <p data-testid="not-found" data-code="not_found">{t('not_found')}</p>;
}
