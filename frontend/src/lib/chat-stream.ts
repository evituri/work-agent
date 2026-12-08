import { EventSourceParserStream } from 'eventsource-parser/stream';
import { fieldErrors, errorCode, type Panel } from './api/client';

/** Same origin: Next.js forwards /api to the backend. */
function apiUrl(path: string): string {
  return new URL(path, window.location.origin).toString();
}

/** Events of the chat's event stream (`POST /api/projects/{id}/messages`). */
export type ChatEvent =
  | { event: 'delta'; data: { text: string } }
  | { event: 'panel'; data: Panel }
  | { event: 'package'; data: { id: string; title: string; version: number } }
  | { event: 'done'; data: { message_id: string } }
  | { event: 'error'; data: { code: 'ai_failed' | 'ai_loop_limit' } };

/** A message the API refused before the agent started (409, 422, …). */
export class MessageRefused extends Error {
  constructor(
    readonly code: string,
    readonly fields: { field: string; code: string }[],
  ) {
    super(code);
  }
}

/**
 * Sends a chat message and reads the answer's event stream to its end, calling `onEvent` for
 * every event. Returns the last event (`done` or `error`).
 */
export async function sendChatMessage(
  projectId: string,
  body: { text: string; photo_ids: string[] },
  onEvent: (event: ChatEvent) => void,
): Promise<ChatEvent> {
  const response = await fetch(apiUrl(`/api/projects/${projectId}/messages`), {
    method: 'POST',
    headers: { 'content-type': 'application/json', accept: 'text/event-stream' },
    credentials: 'same-origin',
    body: JSON.stringify(body),
  });
  if (!response.ok || !response.body) {
    const error = await response.json().catch(() => undefined);
    throw new MessageRefused(errorCode(error), fieldErrors(error));
  }
  const events = response.body.pipeThrough(new TextDecoderStream()).pipeThrough(new EventSourceParserStream());
  const reader = events.getReader();
  let last: ChatEvent | null = null;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    if (!value.event) continue;
    const event = { event: value.event, data: JSON.parse(value.data) } as ChatEvent;
    last = event;
    onEvent(event);
    if (event.event === 'done' || event.event === 'error') break;
  }
  await reader.cancel().catch(() => undefined);
  // A stream that ends without its last event is a failed answer.
  return last && (last.event === 'done' || last.event === 'error') ? last : { event: 'error', data: { code: 'ai_failed' } };
}

/** Uploads a photo to the project; throws the error code on failure. */
export async function uploadPhoto(projectId: string, file: File) {
  const form = new FormData();
  form.append('file', file);
  const response = await fetch(apiUrl(`/api/projects/${projectId}/photos`), { method: 'POST', body: form, credentials: 'same-origin' });
  const body = await response.json().catch(() => undefined);
  if (!response.ok) throw new Error(errorCode(body));
  return body as { id: string; content_type: string; width: number; height: number; created_at: string };
}
