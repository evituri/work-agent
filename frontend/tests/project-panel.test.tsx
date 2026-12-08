import { screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ProjectPanel } from '@/components/project-panel';
import { renderWithApp } from './render';

vi.mock('@/i18n/navigation', async () => (await import('./navigation-mock')).navigationMock);

describe('ProjectPanel', () => {
  it('shows facts with their source, open questions and package cards', () => {
    renderWithApp(
      <ProjectPanel
        projectId="p1"
        panel={{
          facts: [
            { key: 'bathroom_length', label: 'Duljina', value: '250 cm', source: 'stated_by_client', updated_at: '2026-11-23T10:00:00Z' },
            { key: 'wall_tiles', label: 'Zidne pločice', value: '18 m²', source: 'estimated_from_photos', updated_at: '2026-11-23T10:00:00Z' },
          ],
          open_questions: ['Koliko je visok strop?', 'Tko kupuje pločice?'],
        }}
        packages={[
          { id: 'k1', project_id: 'p1', number: 1, title: 'Keramičarski radovi', version: 2, author: 'client', created_at: '2026-11-23T10:00:00Z' },
        ]}
      />,
    );

    const facts = screen.getAllByTestId('project-fact');
    expect(facts.map((f) => [f.dataset.key, f.dataset.value, f.dataset.source])).toEqual([
      ['bathroom_length', '250 cm', 'stated_by_client'],
      ['wall_tiles', '18 m²', 'estimated_from_photos'],
    ]);
    expect(facts[0]).toHaveTextContent('naveo klijent');
    expect(facts[1]).toHaveTextContent('≈ 18 m²');
    expect(facts[1]).toHaveTextContent('procjena s fotografija');
    expect(screen.getAllByTestId('open-question').map((q) => q.textContent)).toEqual(['Koliko je visok strop?', 'Tko kupuje pločice?']);
    const card = screen.getByTestId('package-card');
    expect(card).toHaveAttribute('data-id', 'k1');
    expect(card).toHaveAttribute('data-version', '2');
    expect(card).toHaveTextContent('Keramičarski radovi');
  });

  it('explains what will appear while it is empty', () => {
    renderWithApp(<ProjectPanel projectId="p1" panel={{ facts: [], open_questions: [] }} packages={[]} />);
    expect(screen.queryByTestId('project-fact')).not.toBeInTheDocument();
    expect(screen.queryByTestId('open-question')).not.toBeInTheDocument();
    expect(screen.queryByTestId('package-card')).not.toBeInTheDocument();
  });
});
