import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { NewProjectForm } from '@/components/new-project-form';
import { server } from './msw';
import { renderWithApp } from './render';

vi.mock('@/i18n/navigation', async () => (await import('./navigation-mock')).navigationMock);
const { router } = await import('./navigation-mock');

describe('NewProjectForm', () => {
  beforeEach(() => router.push.mockReset());

  it('asks for a title without calling the API', async () => {
    const calls = vi.fn();
    server.use(http.post('*/api/projects', () => (calls(), HttpResponse.json({}, { status: 201 }))));
    renderWithApp(<NewProjectForm />);

    await userEvent.click(screen.getByTestId('project-create'));

    expect(await screen.findByTestId('project-title-error')).toHaveAttribute('data-code', 'required');
    expect(calls).not.toHaveBeenCalled();
  });

  it('creates the project and opens its page', async () => {
    let body: unknown;
    server.use(
      http.post('*/api/projects', async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ id: 'p1' }, { status: 201 });
      }),
    );
    renderWithApp(<NewProjectForm />);

    await userEvent.type(screen.getByTestId('project-title'), '  Kupaonica Trešnjevka ');
    await userEvent.type(screen.getByTestId('project-city'), 'Zagreb');
    await userEvent.click(screen.getByTestId('project-create'));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith('/projects/p1'));
    expect(body).toEqual({ title: 'Kupaonica Trešnjevka', city: 'Zagreb' });
  });

  it('shows the field error the API returns', async () => {
    server.use(
      http.post('*/api/projects', () =>
        HttpResponse.json(
          { error: { code: 'validation_error', message: 'x', details: { fields: [{ field: 'title', code: 'too_long' }] } } },
          { status: 422 },
        ),
      ),
    );
    renderWithApp(<NewProjectForm />);

    await userEvent.type(screen.getByTestId('project-title'), 'Kupaonica');
    await userEvent.click(screen.getByTestId('project-create'));

    expect(await screen.findByTestId('project-title-error')).toHaveAttribute('data-code', 'too_long');
  });
});
