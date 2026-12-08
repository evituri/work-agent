import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it, vi } from 'vitest';
import { ProjectWorkspace } from '@/components/project-workspace';
import type { ChatMessage, Panel } from '@/lib/api/client';
import { server } from './msw';
import { renderWithApp } from './render';

vi.mock('@/i18n/navigation', async () => (await import('./navigation-mock')).navigationMock);

const project = {
  id: 'p1',
  title: 'Kupaonica Trešnjevka',
  city: 'Zagreb',
  locale: 'hr' as const,
  created_at: '2026-11-23T10:00:00Z',
  updated_at: '2026-11-23T10:00:00Z',
  photo_count: 0,
  package_titles: [],
  open_question_count: 0,
};

const panelAfter: Panel = {
  facts: [{ key: 'bathroom_length', label: 'Duljina', value: '250 cm', source: 'stated_by_client', updated_at: '2026-11-23T10:01:00Z' }],
  open_questions: ['Koliko je visok strop?'],
};

function sse(events: [string, unknown][], hold?: Promise<void>) {
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    async start(controller) {
      for (const [index, [event, data]] of events.entries()) {
        if (index === 1 && hold) await hold;
        controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
      }
      controller.close();
    },
  });
  return new HttpResponse(stream, { headers: { 'content-type': 'text/event-stream' } });
}

/** The API of one project: the saved chat, panel and packages change once an answer is saved. */
function projectApi(answer: (body: { text: string; photo_ids: string[] }) => Response) {
  const state = {
    messages: [] as ChatMessage[],
    panel: { facts: [], open_questions: [] } as Panel,
    packages: [] as unknown[],
    working: false,
  };
  server.use(
    http.get('*/api/projects/p1/messages', () => HttpResponse.json({ items: state.messages, agent_working: state.working })),
    http.get('*/api/projects/p1/panel', () => HttpResponse.json(state.panel)),
    http.get('*/api/projects/p1/packages', () => HttpResponse.json({ items: state.packages })),
    http.post('*/api/projects/p1/messages', async ({ request }) => answer((await request.json()) as { text: string; photo_ids: string[] })),
  );
  return state;
}

describe('ProjectWorkspace', () => {
  it('always shows the AI disclosure', async () => {
    projectApi(() => HttpResponse.json({}));
    renderWithApp(<ProjectWorkspace project={project} />);
    expect(screen.getByTestId('ai-disclosure')).toBeVisible();
    expect(screen.getByTestId('chat-send')).toBeDisabled();
  });

  it("shows someone else's project without the chat input", async () => {
    projectApi(() => HttpResponse.json({}));
    renderWithApp(<ProjectWorkspace project={project} readOnly />);
    expect(screen.getByTestId('chat-read-only')).toBeVisible();
    expect(screen.queryByTestId('chat-input')).not.toBeInTheDocument();
    expect(screen.queryByTestId('chat-send')).not.toBeInTheDocument();
  });

  it('streams the answer, shows that the agent works, then shows the saved chat and panel', async () => {
    let release = () => {};
    const hold = new Promise<void>((resolve) => (release = resolve));
    const state = projectApi((body) => {
      state.messages = [
        { id: 'm1', role: 'user', text: body.text, photo_ids: [], created_at: '2026-11-23T10:00:00Z' },
        { id: 'm2', role: 'assistant', text: 'Hvala!', photo_ids: [], created_at: '2026-11-23T10:00:01Z' },
      ];
      state.panel = panelAfter;
      state.packages = [
        { id: 'k1', project_id: 'p1', number: 1, title: 'Keramičarski radovi', version: 1, author: 'ai', created_at: '2026-11-23T10:00:01Z' },
      ];
      return sse(
        [
          ['delta', { text: 'Hva' }],
          ['delta', { text: 'la!' }],
          ['panel', panelAfter],
          ['package', { id: 'k1', title: 'Keramičarski radovi', version: 1 }],
          ['done', { message_id: 'm2' }],
        ],
        hold,
      );
    });
    renderWithApp(<ProjectWorkspace project={project} />);

    await userEvent.type(screen.getByTestId('chat-input'), 'Kupaonica 250 x 180 cm');
    await userEvent.click(screen.getByTestId('chat-send'));

    expect(await screen.findByTestId('agent-working')).toBeVisible();
    expect(screen.getByTestId('chat-send')).toBeDisabled();
    const answering = screen.getAllByTestId('chat-message').at(-1)!;
    expect(answering).toHaveAttribute('data-role', 'assistant');
    await waitFor(() => expect(answering).toHaveTextContent('Hva'));

    release();

    await waitFor(() => expect(screen.queryByTestId('agent-working')).not.toBeInTheDocument());
    const messages = screen.getAllByTestId('chat-message');
    expect(messages.map((m) => [m.dataset.role, m.textContent])).toEqual([
      ['user', 'Kupaonica 250 x 180 cm'],
      ['assistant', expect.stringContaining('Hvala!')],
    ]);
    const fact = screen.getByTestId('project-fact');
    expect(fact).toHaveAttribute('data-value', '250 cm');
    expect(fact).toHaveAttribute('data-source', 'stated_by_client');
    expect(screen.getByTestId('open-question')).toHaveTextContent('Koliko je visok strop?');
    const card = screen.getByTestId('package-card');
    expect(card).toHaveAttribute('data-version', '1');
    expect(card).toHaveAttribute('href', '/projects/p1/packages/k1');
    expect(screen.getByTestId('chat-input')).toHaveValue('');
  });

  it('shows a failed answer and keeps the client message', async () => {
    const state = projectApi((body) => {
      state.messages = [{ id: 'm1', role: 'user', text: body.text, photo_ids: [], created_at: '2026-11-23T10:00:00Z' }];
      return sse([['error', { code: 'ai_failed' }]]);
    });
    renderWithApp(<ProjectWorkspace project={project} />);

    await userEvent.type(screen.getByTestId('chat-input'), 'Trebam novu keramiku');
    await userEvent.click(screen.getByTestId('chat-send'));

    expect(await screen.findByTestId('chat-error')).toHaveAttribute('data-code', 'ai_failed');
    await waitFor(() => expect(screen.getAllByTestId('chat-message')).toHaveLength(1));
    expect(screen.getByTestId('chat-message')).toHaveAttribute('data-role', 'user');
  });

  it('keeps the text when the API refuses the message', async () => {
    projectApi(() => HttpResponse.json({ error: { code: 'agent_working', message: 'x', details: {} } }, { status: 409 }));
    renderWithApp(<ProjectWorkspace project={project} />);

    await userEvent.type(screen.getByTestId('chat-input'), 'Još nešto');
    await userEvent.click(screen.getByTestId('chat-send'));

    expect(await screen.findByTestId('chat-error')).toHaveAttribute('data-code', 'agent_working');
    expect(screen.getByTestId('chat-input')).toHaveValue('Još nešto');
  });

  it('disables sending while the agent works on an answer started elsewhere', async () => {
    const state = projectApi(() => HttpResponse.json({}));
    state.working = true;
    renderWithApp(<ProjectWorkspace project={project} />);

    expect(await screen.findByTestId('agent-working')).toBeVisible();
    await userEvent.type(screen.getByTestId('chat-input'), 'Halo');
    expect(screen.getByTestId('chat-send')).toBeDisabled();
  });

  it('uploads attached photos and sends their ids with the message', async () => {
    let sent: { text: string; photo_ids: string[] } | undefined;
    const state = projectApi((body) => {
      sent = body;
      state.messages = [{ id: 'm1', role: 'user', text: body.text, photo_ids: body.photo_ids, created_at: '2026-11-23T10:00:00Z' }];
      return sse([['done', { message_id: 'm2' }]]);
    });
    server.use(
      http.post('*/api/projects/p1/photos', () =>
        HttpResponse.json({ id: 'ph1', content_type: 'image/jpeg', width: 10, height: 10, created_at: '2026-11-23T10:00:00Z' }, { status: 201 }),
      ),
    );
    renderWithApp(<ProjectWorkspace project={project} />);

    const file = new File([new Uint8Array([0xff, 0xd8, 0xff])], 'kupaonica.jpg', { type: 'image/jpeg' });
    await userEvent.upload(screen.getByTestId('chat-photo-input'), file);
    await waitFor(() => expect(screen.getByTestId('chat-photo-thumb')).toHaveAttribute('src', '/api/photos/ph1'));
    await userEvent.type(screen.getByTestId('chat-input'), 'Trenutno stanje');
    await userEvent.click(screen.getByTestId('chat-send'));

    await waitFor(() => expect(sent).toEqual({ text: 'Trenutno stanje', photo_ids: ['ph1'] }));
    const mine = await screen.findByTestId('chat-message');
    await waitFor(() => expect(within(mine).getByTestId('chat-photo-thumb')).toHaveAttribute('src', '/api/photos/ph1'));
  });

  it('shows why a photo was refused', async () => {
    projectApi(() => HttpResponse.json({}));
    server.use(
      http.post('*/api/projects/p1/photos', () =>
        HttpResponse.json({ error: { code: 'unsupported_file_type', message: 'x', details: {} } }, { status: 415 }),
      ),
    );
    renderWithApp(<ProjectWorkspace project={project} />);

    const file = new File(['%PDF'], 'tlocrt.jpg', { type: 'image/jpeg' });
    await userEvent.upload(screen.getByTestId('chat-photo-input'), file);

    expect(await screen.findByTestId('chat-error')).toHaveAttribute('data-code', 'unsupported_file_type');
    expect(screen.queryByTestId('chat-photo-thumb')).not.toBeInTheDocument();
  });

  it('switches between the chat and the panel on a phone', async () => {
    projectApi(() => HttpResponse.json({}));
    renderWithApp(<ProjectWorkspace project={project} />);

    expect(screen.getByTestId('view-chat')).toHaveAttribute('aria-selected', 'true');
    await userEvent.click(screen.getByTestId('view-panel'));
    expect(screen.getByTestId('view-panel')).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('complementary')).not.toHaveClass('max-lg:hidden');
    expect(screen.getByRole('region', { name: 'Razgovor' })).toHaveClass('max-lg:hidden');
  });
});
