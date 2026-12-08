'use client';

import { ArrowRight, Camera, X } from 'lucide-react';
import { useTranslations } from 'next-intl';
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { Button } from '@/components/ui/button';
import type { ChatMessage } from '@/lib/api/client';
import { uploadPhoto } from '@/lib/chat-stream';
import { cn } from '@/lib/utils';
import { MarkdownDocument } from './markdown-document';

/** The message being answered right now, shown until the saved chat is loaded again. */
export type PendingAnswer = { text: string; photoIds: string[]; answer: string };

const TEXT_MAX = 4000;
const PHOTOS_MAX = 10;
const ACCEPTED = 'image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif';

type Attachment = { key: string; preview: string | null; photoId: string | null };

export function photoUrl(photoId: string) {
  return `/api/photos/${photoId}`;
}

function PhotoThumb({ src, alt, className }: { src: string; alt: string; className?: string }) {
  // Photos come from our own API with the session cookie; next/image would add nothing here.
  // eslint-disable-next-line @next/next/no-img-element
  return <img data-testid="chat-photo-thumb" src={src} alt={alt} className={cn('rounded-tile bg-placeholder object-cover', className)} />;
}

function UserBubble({ text, photoIds }: { text: string; photoIds: string[] }) {
  const t = useTranslations('Workspace');
  return (
    <div data-testid="chat-message" data-role="user" className="flex max-w-bubble flex-col items-end gap-2 self-end">
      {photoIds.length > 0 && (
        <div className="flex flex-wrap justify-end gap-2">
          {photoIds.map((id) => (
            <PhotoThumb key={id} src={photoUrl(id)} alt={t('photo')} className="h-28 w-40 max-w-full" />
          ))}
        </div>
      )}
      <div className="rounded-bubble bg-surface-muted px-4 py-3 break-words whitespace-pre-wrap">{text}</div>
    </div>
  );
}

function AssistantBubble({ text, children }: { text: string; children?: React.ReactNode }) {
  const t = useTranslations('Workspace');
  return (
    <div data-testid="chat-message" data-role="assistant" className="flex max-w-bubble gap-2.5 self-start">
      <span
        aria-hidden
        className="flex size-8 shrink-0 items-center justify-center rounded-pill bg-primary text-label font-bold text-primary-foreground"
      >
        {t('aiLabel')}
      </span>
      <div className="flex min-w-0 flex-col gap-2 pt-1">
        {text && <MarkdownDocument content={text} className="gap-2" />}
        {children}
      </div>
    </div>
  );
}

export function AgentWorking() {
  const t = useTranslations('Workspace');
  return (
    <span
      data-testid="agent-working"
      role="status"
      className="flex w-fit items-center gap-2 rounded-pill bg-attention px-3 py-1.5 text-small text-attention-foreground"
    >
      <span aria-hidden className="size-2 animate-pulse-dot rounded-pill bg-attention-foreground" />
      {t('working')}
    </span>
  );
}

type ChatProps = {
  projectId: string;
  messages: ChatMessage[];
  pending: PendingAnswer | null;
  working: boolean;
  /** Someone else's project (an admin looking): the chat is shown without the input. */
  readOnly?: boolean;
  error: string | null;
  onError: (code: string | null) => void;
  onSend: (text: string, photoIds: string[]) => Promise<boolean>;
  className?: string;
};

export function Chat({ projectId, messages, pending, working, readOnly = false, error, onError, onSend, className }: ChatProps) {
  const t = useTranslations('Workspace');
  const tErrors = useTranslations('Errors');
  const [text, setText] = useState('');
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const fileInput = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);

  const uploading = attachments.some((a) => a.photoId === null);
  const canSend = !working && !uploading && text.trim().length > 0;

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' });
  }, [messages.length, pending?.answer, pending?.text]);

  async function addFiles(files: FileList | null) {
    if (!files?.length) return;
    onError(null);
    const chosen = Array.from(files);
    if (attachments.length + chosen.length > PHOTOS_MAX) {
      onError('too_many_photos');
      return;
    }
    for (const file of chosen) {
      const key = `${Date.now()}-${Math.random()}`;
      const preview = typeof URL.createObjectURL === 'function' ? URL.createObjectURL(file) : null;
      setAttachments((current) => [...current, { key, preview, photoId: null }]);
      try {
        const photo = await uploadPhoto(projectId, file);
        setAttachments((current) => current.map((a) => (a.key === key ? { ...a, photoId: photo.id } : a)));
      } catch (exc) {
        setAttachments((current) => current.filter((a) => a.key !== key));
        onError(exc instanceof Error ? exc.message : 'unknown_error');
      }
    }
    if (fileInput.current) fileInput.current.value = '';
  }

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!canSend) return;
    if (text.length > TEXT_MAX) {
      onError('too_long');
      return;
    }
    const photoIds = attachments.flatMap((a) => (a.photoId ? [a.photoId] : []));
    const accepted = await onSend(text, photoIds);
    if (accepted) {
      setText('');
      setAttachments([]);
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit();
    }
  }

  return (
    <section aria-label={t('chat')} className={cn('flex flex-col gap-4 rounded-card bg-surface p-4 md:p-5.5', className)}>
      <div
        data-testid="ai-disclosure"
        className="flex items-start gap-2.5 border-b pb-3.5 text-small text-muted-foreground"
      >
        <span className="shrink-0 rounded-sm bg-primary-soft px-2 py-0.5 text-tag font-extrabold tracking-widest text-primary-soft-foreground">
          {t('aiLabel')}
        </span>
        <span>{t('disclosure')}</span>
      </div>

      <div data-testid="chat-messages" className="flex flex-col gap-4">
        {messages.length === 0 && !pending && <p className="text-secondary text-muted-foreground">{t('empty')}</p>}
        {messages.map((message) =>
          message.role === 'user' ? (
            <UserBubble key={message.id} text={message.text} photoIds={message.photo_ids} />
          ) : (
            <AssistantBubble key={message.id} text={message.text} />
          ),
        )}
        {pending && <UserBubble text={pending.text} photoIds={pending.photoIds} />}
        {pending ? (
          <AssistantBubble text={pending.answer}>
            <AgentWorking />
          </AssistantBubble>
        ) : (
          working && <AgentWorking />
        )}
        <div ref={end} />
      </div>

      {error && (
        <p data-testid="chat-error" data-code={error} role="alert" className="text-small font-semibold text-danger">
          {tErrors.has(error) ? tErrors(error) : tErrors('unknown_error')}
        </p>
      )}

      {readOnly ? (
        <p data-testid="chat-read-only" className="border-t pt-3.5 text-small text-muted-foreground">
          {t('readOnly')}
        </p>
      ) : (
        <form onSubmit={submit} className="sticky bottom-0 mt-auto flex flex-col gap-2 bg-surface pb-1">
          {attachments.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {attachments.map((a) => (
                <div key={a.key} className={cn('relative', a.photoId === null && 'opacity-60')}>
                  {a.photoId || a.preview ? (
                    <PhotoThumb src={a.photoId ? photoUrl(a.photoId) : (a.preview as string)} alt={t('photo')} className="size-16" />
                  ) : (
                    <div className="size-16 rounded-tile bg-placeholder" />
                  )}
                  <button
                    type="button"
                    aria-label={t('removePhoto')}
                    onClick={() => setAttachments((current) => current.filter((x) => x.key !== a.key))}
                    className="absolute -top-2 -right-2 flex size-6 items-center justify-center rounded-pill border bg-surface text-foreground"
                  >
                    <X className="size-4" aria-hidden />
                  </button>
                </div>
              ))}
            </div>
          )}
          <div className="flex items-center gap-2 rounded-pill bg-background p-1.5 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-primary">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={t('addPhoto')}
              className="bg-surface"
              onClick={() => fileInput.current?.click()}
            >
              <Camera aria-hidden />
            </Button>
            <input
              ref={fileInput}
              data-testid="chat-photo-input"
              type="file"
              accept={ACCEPTED}
              multiple
              hidden
              onChange={(e) => void addFiles(e.target.files)}
            />
            <label htmlFor="chat-input" className="sr-only">
              {t('message')}
            </label>
            <textarea
              id="chat-input"
              data-testid="chat-input"
              rows={1}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={t('placeholder')}
              className="max-h-40 min-w-0 flex-1 resize-none bg-transparent px-1.5 py-2.5 text-body outline-none field-sizing-content focus-visible:outline-none"
            />
            <Button type="submit" size="icon" data-testid="chat-send" aria-label={t('send')} disabled={!canSend} className="disabled:bg-placeholder disabled:opacity-100">
              <ArrowRight aria-hidden />
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}
