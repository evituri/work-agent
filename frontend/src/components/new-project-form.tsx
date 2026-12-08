'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Link, useRouter } from '@/i18n/navigation';
import { api, errorCode, fieldErrors } from '@/lib/api/client';

const TITLE_MAX = 100;
const CITY_MAX = 100;

const schema = z.object({
  title: z.string().trim().min(1, { error: 'required' }).max(TITLE_MAX, { error: 'too_long' }),
  city: z.string().trim().max(CITY_MAX, { error: 'too_long' }),
});
type Values = z.infer<typeof schema>;

export function NewProjectForm() {
  const t = useTranslations('NewProject');
  const tErrors = useTranslations('Errors');
  const router = useRouter();
  const [serverError, setServerError] = useState<{ field: 'title' | 'city' | null; code: string } | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { title: '', city: '' } });

  async function onSubmit(values: Values) {
    setServerError(null);
    const { data, error } = await api.POST('/api/projects', { body: { title: values.title, city: values.city || null } });
    if (data) {
      router.push(`/projects/${data.id}`);
      return;
    }
    const field = fieldErrors(error)[0];
    if (field && (field.field === 'title' || field.field === 'city')) setServerError({ field: field.field, code: field.code });
    else setServerError({ field: null, code: errorCode(error) });
  }

  const titleCode = form.formState.errors.title?.message ?? (serverError?.field !== 'city' ? serverError?.code : undefined);
  const cityCode = form.formState.errors.city?.message ?? (serverError?.field === 'city' ? serverError.code : undefined);
  const message = (code: string) => (tErrors.has(code) ? tErrors(code) : tErrors('unknown_error'));
  const submitting = form.formState.isSubmitting || form.formState.isSubmitSuccessful;

  return (
    <form
      onSubmit={form.handleSubmit(onSubmit)}
      noValidate
      className="flex w-full max-w-form flex-col gap-5 rounded-card bg-surface p-6 md:p-8"
    >
      <div className="flex flex-col gap-1.5">
        <div className="text-secondary text-muted-foreground">
          <Link href="/app">{t('back')}</Link>
        </div>
        <h1 className="text-page font-extrabold">{t('title')}</h1>
        <p className="text-body text-muted-foreground">{t('intro')}</p>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="project-title">{t('name')}</Label>
        <Input
          id="project-title"
          data-testid="project-title"
          placeholder={t('namePlaceholder')}
          aria-invalid={titleCode ? true : undefined}
          aria-describedby={titleCode ? 'project-title-error' : undefined}
          {...form.register('title')}
        />
        {titleCode && (
          <p id="project-title-error" data-testid="project-title-error" data-code={titleCode} role="alert" className="text-small font-semibold text-danger">
            {message(titleCode)}
          </p>
        )}
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="project-city">
          {t('city')} <span className="font-normal text-muted-foreground">{t('optional')}</span>
        </Label>
        <Input
          id="project-city"
          data-testid="project-city"
          autoComplete="address-level2"
          aria-invalid={cityCode ? true : undefined}
          {...form.register('city')}
        />
        {cityCode && (
          <p data-testid="project-city-error" data-code={cityCode} role="alert" className="text-small font-semibold text-danger">
            {message(cityCode)}
          </p>
        )}
      </div>
      <Button type="submit" size="lg" data-testid="project-create" disabled={submitting}>
        {submitting ? t('creating') : t('create')}
      </Button>
    </form>
  );
}
