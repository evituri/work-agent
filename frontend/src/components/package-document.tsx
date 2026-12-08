'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Pencil } from 'lucide-react';
import { useSearchParams } from 'next/navigation';
import { useFormatter, useTranslations } from 'next-intl';
import { useState } from 'react';
import { toast } from 'sonner';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog';
import { Button, buttonVariants } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Link, usePathname, useRouter } from '@/i18n/navigation';
import { api, errorCode, fieldErrors, type Package, type Project } from '@/lib/api/client';
import { keys, loadMessages, loadPackage, loadPanel, loadVersions, WORKING_POLL_MS } from '@/lib/queries';
import { cn } from '@/lib/utils';
import { MarkdownDocument } from './markdown-document';
import { PackageEditor } from './package-editor';
import { OpenQuestions } from './project-panel';

const TITLE_MAX = 100;
const CONTENT_MAX = 50_000;

function parseVersion(value: string | null): number | null {
  const number = value === null ? NaN : Number(value);
  return Number.isInteger(number) && number > 0 ? number : null;
}

function Mono({ children }: { children: React.ReactNode }) {
  return <span className="font-mono font-medium">{children}</span>;
}

type Props = { project: Project; packageId: string; canEdit: boolean };

/** A package document: read any version, edit the latest, download as PDF, delete. */
export function PackageDocument({ project, packageId, canEdit }: Props) {
  const t = useTranslations('Package');
  const tErrors = useTranslations('Errors');
  const format = useFormatter();
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const requested = parseVersion(useSearchParams().get('version'));

  const [editing, setEditing] = useState(false);
  const [draftTitle, setDraftTitle] = useState('');
  const [draftContent, setDraftContent] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pkg = useQuery({ queryKey: keys.package(packageId, requested), queryFn: () => loadPackage(packageId, requested) });
  const versions = useQuery({ queryKey: keys.versions(packageId), queryFn: () => loadVersions(packageId) });
  const panel = useQuery({ queryKey: keys.panel(project.id), queryFn: () => loadPanel(project.id) });
  const messages = useQuery({
    queryKey: keys.messages(project.id),
    queryFn: () => loadMessages(project.id),
    refetchInterval: (query) => (query.state.data?.agent_working ? WORKING_POLL_MS : false),
  });

  const working = Boolean(messages.data?.agent_working);
  const latestVersion = versions.data?.[0]?.version ?? pkg.data?.version ?? null;
  const shown = pkg.data;
  const isOld = shown !== undefined && latestVersion !== null && shown.version !== latestVersion;
  const message = (code: string) => (tErrors.has(code) ? tErrors(code) : tErrors('unknown_error'));

  function startEditing(current: Package) {
    setError(null);
    setDraftTitle(current.title);
    setDraftContent(current.content);
    setEditing(true);
  }

  async function onWorking() {
    await queryClient.invalidateQueries({ queryKey: keys.messages(project.id) });
  }

  async function save() {
    if (!shown) return;
    setError(null);
    const title = draftTitle.trim();
    if (!title) return setError('required');
    if (title.length > TITLE_MAX || draftContent.length > CONTENT_MAX) return setError('too_long');
    setSaving(true);
    const { data, error: failure } = await api.PUT('/api/packages/{package_id}', {
      params: { path: { package_id: packageId } },
      body: { base_version: shown.version, title, content: draftContent },
    });
    setSaving(false);
    if (!data) {
      const code = fieldErrors(failure)[0]?.code ?? errorCode(failure);
      setError(code);
      if (code === 'agent_working') await onWorking();
      return;
    }
    queryClient.setQueryData(keys.package(packageId, null), data);
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: keys.versions(packageId) }),
      queryClient.invalidateQueries({ queryKey: keys.packages(project.id) }),
    ]);
    setEditing(false);
    toast.success(t('saved', { version: data.version }));
    if (requested !== null) router.replace(pathname);
  }

  async function remove() {
    setError(null);
    const { error: failure, response } = await api.DELETE('/api/packages/{package_id}', {
      params: { path: { package_id: packageId } },
    });
    if (!response.ok) {
      const code = errorCode(failure);
      setError(code);
      if (code === 'agent_working') await onWorking();
      return;
    }
    await queryClient.invalidateQueries({ queryKey: keys.packages(project.id) });
    router.push(`/projects/${project.id}`);
  }

  const breadcrumb = (
    <div className="text-secondary text-muted-foreground">
      <Link href="/app">{t('back')}</Link> / <Link href={`/projects/${project.id}`}>{project.title}</Link>
      {editing && <> / {t('editing')}</>}
    </div>
  );

  const errorLine = error && (
    <p data-testid="package-error" data-code={error} role="alert" className="text-small font-semibold text-danger">
      {message(error)}
    </p>
  );

  const lockedNotice = working && (
    <p
      data-testid="package-locked"
      role="status"
      className="flex w-fit items-center gap-2 rounded-pill bg-attention px-3 py-1.5 text-small text-attention-foreground"
    >
      <span aria-hidden className="size-2 animate-pulse-dot rounded-pill bg-attention-foreground" />
      {t('locked')}
    </p>
  );

  if (!shown) {
    return (
      <div className="flex flex-col gap-4">
        {breadcrumb}
        {pkg.isError ? <p data-testid="not-found" data-code="not_found">{tErrors('not_found')}</p> : null}
      </div>
    );
  }

  if (editing) {
    return (
      <div className="flex w-full max-w-5xl flex-col gap-4">
        {breadcrumb}
        {lockedNotice}
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex min-w-0 flex-1 basis-80 flex-col gap-1">
            <Label htmlFor="package-title-input" className="text-small text-muted-foreground">
              {t('titleLabel')}
            </Label>
            <Input
              id="package-title-input"
              data-testid="package-title-input"
              value={draftTitle}
              maxLength={TITLE_MAX}
              onChange={(e) => setDraftTitle(e.target.value)}
              className="text-section font-extrabold"
            />
          </div>
          <div className="flex flex-wrap gap-2.5">
            <Button variant="outline" data-testid="package-cancel" onClick={() => setEditing(false)}>
              {t('cancel')}
            </Button>
            <Button data-testid="package-save" onClick={() => void save()} disabled={working || saving}>
              {saving ? t('saving') : t('save', { version: shown.version + 1 })}
            </Button>
          </div>
        </div>
        {errorLine}
        <PackageEditor content={shown.content} onChange={setDraftContent} disabled={working} />
        <p className="text-small text-muted-foreground">{t('editHint')}</p>
      </div>
    );
  }

  const pdfHref = `/api/packages/${packageId}/pdf?version=${shown.version}`;

  return (
    <div data-testid="package-view" data-version={shown.version} className="flex flex-col gap-4">
      {breadcrumb}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1.5">
          <h1 data-testid="package-title" className="text-page font-extrabold break-words">
            {shown.title}
          </h1>
          <span className="text-secondary text-muted-foreground">
            {t('version')} <Mono>{shown.version}</Mono> ·{' '}
            {t('meta', {
              author: t(`author_${shown.author}`),
              date: format.dateTime(new Date(shown.created_at), { dateStyle: 'short', timeStyle: 'short' }),
            })}
          </span>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <a href={pdfHref} download data-testid="package-download-pdf" className={buttonVariants({ variant: 'outline' })}>
            <Download aria-hidden />
            {t('downloadPdf')}
          </a>
          {canEdit && !isOld && (
            <Button data-testid="package-edit" onClick={() => startEditing(shown)} disabled={working}>
              <Pencil aria-hidden />
              {t('edit')}
            </Button>
          )}
        </div>
      </div>

      {lockedNotice}
      {isOld && (
        <p data-testid="package-old-version-notice" role="status" className="flex flex-wrap items-center gap-2 rounded-tile bg-primary-soft px-3.5 py-2.5 text-secondary text-primary-soft-foreground">
          {t('oldVersion', { version: shown.version })}
          <Link href={pathname} className="font-semibold">
            {t('showLatest')}
          </Link>
        </p>
      )}
      {errorLine}

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-4">
        <article className="min-w-0 rounded-card bg-surface px-5 py-5 md:px-7.5 md:py-6.5 lg:col-span-3">
          <MarkdownDocument testId="package-content" content={shown.content} />
        </article>

        <aside className="flex flex-col gap-3.5 text-secondary">
          {(panel.data?.open_questions.length ?? 0) > 0 ? (
            <OpenQuestions questions={panel.data?.open_questions ?? []} title={t('questions')} />
          ) : (
            <p className="rounded-card bg-surface px-4.5 py-4 text-muted-foreground">{t('noQuestions')}</p>
          )}

          <nav data-testid="package-versions" aria-label={t('versions')} className="flex flex-col gap-1 rounded-card bg-surface p-3.5">
            <h2 className="mb-1.5 ml-1 text-secondary font-extrabold">{t('versions')}</h2>
            {(versions.data ?? []).map((v) => {
              const current = v.version === shown.version;
              return (
                <Link
                  key={v.version}
                  href={v.version === latestVersion ? pathname : { pathname, query: { version: v.version } }}
                  data-testid="package-version-link"
                  data-version={v.version}
                  data-author={v.author}
                  aria-current={current ? 'page' : undefined}
                  className={cn(
                    'flex min-h-11 items-center justify-between gap-2 rounded-tile px-3 text-foreground no-underline hover:bg-surface-muted hover:text-foreground',
                    current && 'bg-primary-soft font-semibold text-primary-soft-foreground hover:bg-primary-soft',
                  )}
                >
                  <span>
                    {t('version')} <Mono>{v.version}</Mono> · {t(`authorShort_${v.author}`)}
                  </span>
                  <span className={cn(!current && 'text-muted-foreground')}>
                    {format.dateTime(new Date(v.created_at), { dateStyle: 'short', timeStyle: 'short' })}
                  </span>
                </Link>
              );
            })}
          </nav>

          {canEdit && (
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button variant="danger" data-testid="package-delete" className="self-start" disabled={working}>
                  {t('delete')}
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogTitle>{t('deleteTitle')}</AlertDialogTitle>
                <AlertDialogDescription>{t('deleteText', { title: shown.title })}</AlertDialogDescription>
                <AlertDialogFooter>
                  <AlertDialogCancel>{t('deleteCancel')}</AlertDialogCancel>
                  <AlertDialogAction data-testid="package-delete-confirm" onClick={() => void remove()}>
                    {t('deleteConfirm')}
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          )}
        </aside>
      </div>
    </div>
  );
}
