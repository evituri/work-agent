import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { PackageDocument } from '@/components/package-document';
import { server } from './msw';
import { renderWithApp } from './render';

vi.mock('@/i18n/navigation', async () => (await import('./navigation-mock')).navigationMock);
const { router } = await import('./navigation-mock');

let search = new URLSearchParams();
vi.mock('next/navigation', () => ({ useSearchParams: () => search }));

// The rich-text editor is tested on its own; here it is a plain text area editing the markdown.
vi.mock('@/components/package-editor', () => ({
  PackageEditor: ({ content, onChange, disabled }: { content: string; onChange: (v: string) => void; disabled?: boolean }) => (
    <textarea data-testid="package-editor" defaultValue={content} disabled={disabled} onChange={(e) => onChange(e.target.value)} />
  ),
}));

const project = {
  id: 'p1',
  title: 'Stan Trešnjevka',
  city: 'Zagreb',
  locale: 'hr' as const,
  created_at: '2026-11-23T10:00:00Z',
  updated_at: '2026-11-23T10:00:00Z',
  photo_count: 0,
  package_titles: ['Keramičarski radovi'],
  open_question_count: 1,
};

const version = (n: number, author: 'ai' | 'client', content: string) => ({
  id: 'k1',
  project_id: 'p1',
  number: 1,
  title: 'Keramičarski radovi',
  version: n,
  author,
  created_at: '2026-11-23T10:00:00Z',
  content,
});

function api({ working = false, versions = [version(1, 'ai', '## Opseg radova\n- Zidne pločice\n')] } = {}) {
  const state = { versions, working, saved: undefined as unknown };
  server.use(
    http.get('*/api/packages/k1', ({ request }) => {
      const wanted = new URL(request.url).searchParams.get('version');
      const found = wanted ? state.versions.find((v) => v.version === Number(wanted)) : state.versions.at(-1);
      return found ? HttpResponse.json(found) : HttpResponse.json({ error: { code: 'not_found', message: 'x', details: {} } }, { status: 404 });
    }),
    http.get('*/api/packages/k1/versions', () =>
      HttpResponse.json({ items: [...state.versions].reverse().map((v) => ({ version: v.version, author: v.author, created_at: v.created_at })) }),
    ),
    http.get('*/api/projects/p1/panel', () => HttpResponse.json({ facts: [], open_questions: ['Tko kupuje pločice?'] })),
    http.get('*/api/projects/p1/messages', () => HttpResponse.json({ items: [], agent_working: state.working })),
  );
  return state;
}

describe('PackageDocument', () => {
  beforeEach(() => {
    search = new URLSearchParams();
    router.push.mockReset();
    router.replace.mockReset();
  });

  it('shows the latest version with its versions, open questions and PDF link', async () => {
    api({ versions: [version(1, 'ai', '- širina 180 cm\n'), version(2, 'client', '- širina 200 cm\n')] });
    renderWithApp(<PackageDocument project={project} packageId="k1" canEdit />);

    const view = await screen.findByTestId('package-view');
    expect(view).toHaveAttribute('data-version', '2');
    expect(screen.getByTestId('package-title')).toHaveTextContent('Keramičarski radovi');
    expect(screen.getByTestId('package-content')).toHaveTextContent('širina 200 cm');
    await waitFor(() => expect(screen.getAllByTestId('package-version-link')).toHaveLength(2));
    expect(screen.getAllByTestId('package-version-link').map((l) => [l.dataset.version, l.dataset.author])).toEqual([
      ['2', 'client'],
      ['1', 'ai'],
    ]);
    expect(await screen.findByTestId('open-question')).toHaveTextContent('Tko kupuje pločice?');
    expect(screen.getByTestId('package-download-pdf')).toHaveAttribute('href', '/api/packages/k1/pdf?version=2');
    expect(screen.getByTestId('package-edit')).toBeEnabled();
    expect(screen.queryByTestId('package-old-version-notice')).not.toBeInTheDocument();
  });

  it('shows an old version without editing', async () => {
    search = new URLSearchParams('version=1');
    api({ versions: [version(1, 'ai', '- širina 180 cm\n'), version(2, 'client', '- širina 200 cm\n')] });
    renderWithApp(<PackageDocument project={project} packageId="k1" canEdit />);

    expect(await screen.findByTestId('package-view')).toHaveAttribute('data-version', '1');
    expect(screen.getByTestId('package-content')).toHaveTextContent('širina 180 cm');
    expect(await screen.findByTestId('package-old-version-notice')).toBeVisible();
    expect(screen.queryByTestId('package-edit')).not.toBeInTheDocument();
  });

  it('is locked while the agent works', async () => {
    api({ working: true });
    renderWithApp(<PackageDocument project={project} packageId="k1" canEdit />);

    expect(await screen.findByTestId('package-locked')).toBeVisible();
    expect(screen.getByTestId('package-edit')).toBeDisabled();
  });

  it('saves an edit as a new version based on the version shown', async () => {
    const state = api();
    let body: { base_version: number; title: string; content: string } | undefined;
    server.use(
      http.put('*/api/packages/k1', async ({ request }) => {
        body = (await request.json()) as typeof body;
        const saved = version(2, 'client', body!.content);
        state.versions = [...state.versions, saved];
        return HttpResponse.json(saved);
      }),
    );
    renderWithApp(<PackageDocument project={project} packageId="k1" canEdit />);

    await userEvent.click(await screen.findByTestId('package-edit'));
    const editor = screen.getByTestId('package-editor');
    await userEvent.type(editor, '- Fuga: siva');
    await userEvent.click(screen.getByTestId('package-save'));

    expect(await screen.findByTestId('package-view')).toHaveAttribute('data-version', '2');
    expect(body?.base_version).toBe(1);
    expect(body?.content).toContain('- Fuga: siva');
    expect(screen.getByTestId('package-content')).toHaveTextContent('Fuga: siva');
  });

  it('shows a refused save and stays in the editor', async () => {
    api();
    server.use(
      http.put('*/api/packages/k1', () =>
        HttpResponse.json({ error: { code: 'version_conflict', message: 'x', details: {} } }, { status: 409 }),
      ),
    );
    renderWithApp(<PackageDocument project={project} packageId="k1" canEdit />);

    await userEvent.click(await screen.findByTestId('package-edit'));
    await userEvent.click(screen.getByTestId('package-save'));

    expect(await screen.findByTestId('package-error')).toHaveAttribute('data-code', 'version_conflict');
    expect(screen.getByTestId('package-editor')).toBeVisible();
  });

  it('deletes after confirmation and goes back to the project', async () => {
    api();
    let deleted = false;
    server.use(
      http.delete('*/api/packages/k1', () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
      http.get('*/api/projects/p1/packages', () => HttpResponse.json({ items: [] })),
    );
    renderWithApp(<PackageDocument project={project} packageId="k1" canEdit />);

    await userEvent.click(await screen.findByTestId('package-delete'));
    expect(deleted).toBe(false);
    await userEvent.click(await screen.findByTestId('package-delete-confirm'));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith('/projects/p1'));
    expect(deleted).toBe(true);
  });

  it('offers no editing to someone who may only read', async () => {
    api();
    renderWithApp(<PackageDocument project={project} packageId="k1" canEdit={false} />);
    expect(await screen.findByTestId('package-view')).toBeVisible();
    expect(screen.queryByTestId('package-edit')).not.toBeInTheDocument();
    expect(screen.queryByTestId('package-delete')).not.toBeInTheDocument();
  });
});
