'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Link } from '@/i18n/navigation';
import type { Project } from '@/lib/api/client';
import { MessageRefused, sendChatMessage } from '@/lib/chat-stream';
import { keys, loadMessages, loadPackages, loadPanel, WORKING_POLL_MS } from '@/lib/queries';
import { cn } from '@/lib/utils';
import { Chat, type PendingAnswer } from './chat';
import { ProjectPanel } from './project-panel';

type View = 'chat' | 'panel';

/** The project page: the chat and the panel side by side; on a phone, two switchable views. */
export function ProjectWorkspace({ project, readOnly = false }: { project: Project; readOnly?: boolean }) {
  const t = useTranslations('Workspace');
  const queryClient = useQueryClient();
  const [view, setView] = useState<View>('chat');
  const [pending, setPending] = useState<PendingAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);

  const messages = useQuery({
    queryKey: keys.messages(project.id),
    queryFn: () => loadMessages(project.id),
    // Someone else's answer (another tab) is followed until it ends.
    refetchInterval: (query) => (query.state.data?.agent_working && !pending ? WORKING_POLL_MS : false),
  });
  const panel = useQuery({ queryKey: keys.panel(project.id), queryFn: () => loadPanel(project.id) });
  const packages = useQuery({ queryKey: keys.packages(project.id), queryFn: () => loadPackages(project.id) });

  const working = pending !== null || Boolean(messages.data?.agent_working);

  async function refresh() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: keys.messages(project.id) }),
      queryClient.invalidateQueries({ queryKey: keys.panel(project.id) }),
      queryClient.invalidateQueries({ queryKey: keys.packages(project.id) }),
    ]);
  }

  /** Sends a message; true once the API accepted it (the input can then be cleared). */
  async function send(text: string, photoIds: string[]): Promise<boolean> {
    setError(null);
    setPending({ text, photoIds, answer: '' });
    try {
      const last = await sendChatMessage(project.id, { text, photo_ids: photoIds }, (event) => {
        if (event.event === 'delta') {
          setPending((current) => current && { ...current, answer: current.answer + event.data.text });
        } else if (event.event === 'panel') {
          queryClient.setQueryData(keys.panel(project.id), event.data);
        }
      });
      if (last.event === 'error') setError(last.data.code);
      return true;
    } catch (exc) {
      if (exc instanceof MessageRefused) {
        setError(exc.fields[0]?.code ?? exc.code);
        return false;
      }
      setError('ai_failed');
      return true;
    } finally {
      await refresh();
      setPending(null);
    }
  }

  const packageCount = packages.data?.length ?? 0;

  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex flex-col gap-1">
        <div className="text-secondary text-muted-foreground">
          <Link href="/app">{t('back')}</Link>
        </div>
        <div className="flex flex-wrap items-baseline gap-3">
          <h1 className="text-page font-extrabold break-words">{project.title}</h1>
          {project.city && <span className="text-secondary text-muted-foreground">{project.city}</span>}
        </div>
      </div>

      <div role="tablist" aria-label={t('views')} className="grid grid-cols-2 rounded-pill bg-surface-muted p-1 lg:hidden">
        {(['chat', 'panel'] as const).map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            data-testid={`view-${name}`}
            aria-selected={view === name}
            onClick={() => setView(name)}
            className={cn(
              'min-h-11 rounded-pill text-secondary font-semibold text-muted-foreground',
              view === name && 'bg-surface font-bold text-foreground',
            )}
          >
            {name === 'chat' ? t('viewChat') : t('viewPanel', { count: packageCount })}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-3">
        <Chat
          className={cn('lg:col-span-2', view !== 'chat' && 'max-lg:hidden')}
          projectId={project.id}
          messages={messages.data?.items ?? []}
          pending={pending}
          working={working}
          readOnly={readOnly}
          error={error}
          onError={setError}
          onSend={send}
        />
        <ProjectPanel
          className={cn(view !== 'panel' && 'max-lg:hidden')}
          projectId={project.id}
          panel={panel.data ?? { facts: [], open_questions: [] }}
          packages={packages.data ?? []}
        />
      </div>
    </div>
  );
}
