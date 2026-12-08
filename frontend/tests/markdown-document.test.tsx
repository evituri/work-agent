import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { MarkdownDocument } from '@/components/markdown-document';
import { renderWithApp } from './render';

describe('MarkdownDocument', () => {
  it('shows raw HTML as text, never renders it', () => {
    const { container } = renderWithApp(<MarkdownDocument testId="doc" content={'- Napomena: <b>važno</b>\n\n<script>alert(1)</script>\n'} />);
    expect(screen.getByTestId('doc')).toHaveTextContent('<b>važno</b>');
    expect(container.querySelector('b')).toBeNull();
    expect(container.querySelector('script')).toBeNull();
  });

  it('renders tables in their own box with source tags and right-aligned quantities', () => {
    renderWithApp(
      <MarkdownDocument
        testId="doc"
        content={'| Stavka | Količina | Izvor |\n|---|---:|---|\n| Pod | 4,5 m² | KLIJENT |\n| Zidovi | 18 m² | procjena s fotografija |\n'}
      />,
    );
    const doc = screen.getByTestId('doc');
    expect(doc.querySelector('.table-box table')).not.toBeNull();
    const tags = doc.querySelectorAll('[data-source]');
    expect(Array.from(tags).map((t) => [t.getAttribute('data-source'), t.textContent])).toEqual([
      ['stated_by_client', 'KLIJENT'],
      ['estimated_from_photos', 'FOTO'],
    ]);
    expect(doc).toHaveTextContent('KLIJENT naveo klijent · MJERENO izmjereno · FOTO procjena s fotografija');
    const quantity = within(doc).getByText('4,5 m²');
    expect(quantity.closest('td')).toHaveAttribute('align', 'right');
  });
});
