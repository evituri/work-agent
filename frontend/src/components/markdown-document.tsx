'use client';

import { useTranslations } from 'next-intl';
import { Children, isValidElement, type ReactNode } from 'react';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { FactSource } from '@/lib/api/client';
import { cn } from '@/lib/utils';
import { SOURCES, SourceTag } from './source-tag';

function textOf(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textOf).join('');
  if (isValidElement<{ children?: ReactNode }>(node)) return textOf(node.props.children);
  return '';
}

type HastNode = { type: string; tagName?: string; value?: string; children?: HastNode[] };

function hastText(node: HastNode): string {
  return node.type === 'text' ? (node.value ?? '') : (node.children ?? []).map(hastText).join('');
}

function hastCells(node: HastNode): HastNode[] {
  if (node.tagName === 'td') return [node];
  return (node.children ?? []).flatMap(hastCells);
}

/** The source a table cell names, by its short or full tag, if any. */
function useSourceOf() {
  const t = useTranslations('Sources');
  return (text: string): FactSource | null => {
    const value = text.trim().replace(/^\((.*)\)$/, '$1').toLowerCase();
    if (!value) return null;
    for (const source of SOURCES) {
      if (value === t(`short.${source}`).toLowerCase() || value === t(source).toLowerCase()) return source;
    }
    return null;
  };
}

/**
 * A package document from markdown. Raw HTML in the markdown is shown as text, never rendered.
 * Tables scroll sideways inside their own box; a cell holding a source tag shows it as a tag.
 */
export function MarkdownDocument({ content, className, testId }: { content: string; className?: string; testId?: string }) {
  const t = useTranslations('Sources');
  const sourceOf = useSourceOf();
  const components: Components = {
    table: ({ children, node }) => {
      const tagged = node ? hastCells(node as HastNode).some((cell) => sourceOf(hastText(cell)) !== null) : false;
      return (
        <div className="flex flex-col gap-2">
          <div className="table-box">
            <table>{children}</table>
          </div>
          {tagged && <p className="text-label text-muted-foreground">{t('legend')}</p>}
        </div>
      );
    },
    td: ({ children, style, ...props }) => {
      const source = sourceOf(textOf(Children.toArray(children)));
      const align = (style as { textAlign?: string } | undefined)?.textAlign;
      return (
        <td align={align === 'right' ? 'right' : undefined} {...props}>
          {source ? <SourceTag source={source} short /> : children}
        </td>
      );
    },
    th: ({ children, style, ...props }) => {
      const align = (style as { textAlign?: string } | undefined)?.textAlign;
      return (
        <th align={align === 'right' ? 'right' : undefined} {...props}>
          {children}
        </th>
      );
    },
  };
  return (
    <div data-testid={testId} className={cn('doc', className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
    </div>
  );
}
