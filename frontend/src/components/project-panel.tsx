'use client';

import { ChevronRight } from 'lucide-react';
import { useFormatter, useNow, useTranslations } from 'next-intl';
import { Link } from '@/i18n/navigation';
import type { Fact, PackageSummary, Panel } from '@/lib/api/client';
import { formatWhen } from '@/lib/time';
import { cn } from '@/lib/utils';
import { SourceTag } from './source-tag';

export function FactTile({ fact }: { fact: Fact }) {
  const estimated = fact.source === 'estimated_from_photos';
  return (
    <div
      data-testid="project-fact"
      data-key={fact.key}
      data-value={fact.value}
      data-source={fact.source}
      className="flex min-w-0 flex-col gap-1 rounded-tile bg-surface-muted px-3 py-2.5"
    >
      <span className="text-label text-muted-foreground">{fact.label}</span>
      <span className="text-value font-extrabold break-words">
        {estimated && <span aria-hidden>≈ </span>}
        {fact.value}
      </span>
      <SourceTag source={fact.source} />
    </div>
  );
}

export function OpenQuestions({ questions, title }: { questions: string[]; title: string }) {
  if (questions.length === 0) return null;
  return (
    <div className="flex flex-col gap-1.5 rounded-card bg-attention px-4.5 py-4 text-secondary text-attention-foreground">
      <h2 className="text-secondary font-extrabold">{title}</h2>
      <ul className="flex flex-col gap-1.5">
        {questions.map((question, index) => (
          <li key={`${index}-${question}`} data-testid="open-question">
            {question}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function PackageCard({ projectId, item }: { projectId: string; item: PackageSummary }) {
  const t = useTranslations('Workspace');
  const tTime = useTranslations('Time');
  const format = useFormatter();
  const now = useNow({ updateInterval: 60_000 });
  return (
    <Link
      href={`/projects/${projectId}/packages/${item.id}`}
      data-testid="package-card"
      data-id={item.id}
      data-version={item.version}
      className="flex items-center justify-between gap-3 rounded-card bg-surface px-4.5 py-4 text-foreground no-underline hover:text-foreground"
    >
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="text-card font-extrabold break-words">{item.title}</span>
        <span className="text-small text-muted-foreground">
          {t('packageMeta', { version: item.version, when: formatWhen(item.created_at, now, format, tTime('justNow')) })}
        </span>
      </span>
      <ChevronRight className="size-5 shrink-0 text-primary" aria-hidden />
    </Link>
  );
}

type Props = { projectId: string; panel: Panel; packages: PackageSummary[]; className?: string };

export function ProjectPanel({ projectId, panel, packages, className }: Props) {
  const t = useTranslations('Workspace');
  return (
    <aside aria-label={t('panel')} className={cn('flex flex-col gap-3.5 text-secondary', className)}>
      <div className="flex flex-col gap-3 rounded-card bg-surface p-4.5">
        <h2 className="text-card font-extrabold">{t('facts')}</h2>
        {panel.facts.length === 0 ? (
          <p className="text-muted-foreground">{t('noFacts')}</p>
        ) : (
          <div className="grid grid-cols-2 gap-2.5">
            {panel.facts.map((fact) => (
              <FactTile key={fact.key} fact={fact} />
            ))}
          </div>
        )}
      </div>

      <OpenQuestions questions={panel.open_questions} title={t('questions')} />

      <div className="flex flex-col gap-2.5">
        <h2 className="text-card font-extrabold">{t('packages')}</h2>
        {packages.length === 0 ? (
          <p className="text-muted-foreground">{t('noPackages')}</p>
        ) : (
          packages.map((item) => <PackageCard key={item.id} projectId={projectId} item={item} />)
        )}
      </div>
    </aside>
  );
}
