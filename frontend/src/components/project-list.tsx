import { Plus } from 'lucide-react';
import { getFormatter, getNow, getTranslations } from 'next-intl/server';
import { Button } from '@/components/ui/button';
import { Link } from '@/i18n/navigation';
import type { Project } from '@/lib/api/client';
import { formatWhen } from '@/lib/time';

export async function ProjectList({ projects }: { projects: Project[] }) {
  const t = await getTranslations('Projects');
  const tTime = await getTranslations('Time');
  const format = await getFormatter();
  const now = await getNow();

  return (
    <section className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-page font-extrabold">{t('title')}</h1>
        {projects.length > 0 && (
          <Button asChild>
            <Link href="/projects/new" data-testid="new-project">
              <Plus aria-hidden />
              {t('new')}
            </Link>
          </Button>
        )}
      </div>

      {projects.length === 0 ? (
        <div
          data-testid="project-list-empty"
          className="flex flex-col items-center gap-2.5 rounded-card border-2 border-dashed border-placeholder p-7 text-center text-secondary text-muted-foreground"
        >
          <h2 className="text-card font-extrabold text-foreground">{t('emptyTitle')}</h2>
          <p>{t('emptyText')}</p>
          <Button asChild>
            <Link href="/projects/new" data-testid="new-project">
              {t('emptyAction')}
            </Link>
          </Button>
        </div>
      ) : (
        <ul data-testid="project-list" className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {projects.map((project) => (
            <li key={project.id} data-testid="project-row" data-id={project.id}>
              <Link
                href={`/projects/${project.id}`}
                className="flex h-full flex-col gap-3 rounded-card bg-surface px-5.5 py-5 text-foreground no-underline hover:text-foreground focus-visible:outline-2"
              >
                <div className="flex items-start justify-between gap-3">
                  <span className="flex min-w-0 flex-col gap-0.5">
                    <span className="text-section font-extrabold break-words">{project.title}</span>
                    {project.city && <span className="text-secondary text-muted-foreground">{project.city}</span>}
                  </span>
                  {project.open_question_count > 0 && (
                    <span className="shrink-0 rounded-pill bg-attention px-2.5 py-0.5 text-label font-semibold text-attention-foreground">
                      {t('questions', { count: project.open_question_count })}
                    </span>
                  )}
                </div>
                {project.package_titles.length > 0 ? (
                  <span className="flex flex-wrap gap-2">
                    {project.package_titles.map((title, index) => (
                      <span key={`${index}-${title}`} className="rounded-pill bg-surface-muted px-3 py-1 text-small">
                        {title}
                      </span>
                    ))}
                  </span>
                ) : (
                  <span className="text-secondary text-muted-foreground">{t('noPackages')}</span>
                )}
                <span className="text-small text-muted-foreground">
                  {t('changed', { when: formatWhen(project.updated_at, now, format, tTime('justNow')) })}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
