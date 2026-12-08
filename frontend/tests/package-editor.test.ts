import { Editor } from '@tiptap/react';
import { afterEach, describe, expect, it } from 'vitest';
import { editorExtensions } from '@/components/package-editor';

const editors: Editor[] = [];
afterEach(() => editors.splice(0).forEach((e) => e.destroy()));

function load(markdown: string) {
  const editor = new Editor({ extensions: editorExtensions(), content: markdown, contentType: 'markdown' });
  editors.push(editor);
  return editor;
}

describe('the package editor', () => {
  it('reads headings, lists, bold and tables from markdown and writes them back', () => {
    const editor = load('## Opseg radova\n\n- Zidne **pločice**\n- Pod\n\n| Stavka | Količina |\n| --- | --- |\n| Pod | 4,5 m² |\n');
    const types = new Set<string>();
    editor.state.doc.descendants((node) => void types.add(node.type.name));
    expect([...types]).toEqual(expect.arrayContaining(['heading', 'bulletList', 'listItem', 'table', 'tableRow']));
    const markdown = editor.getMarkdown();
    expect(markdown).toContain('## Opseg radova');
    expect(markdown).toContain('**pločice**');
    expect(markdown).toMatch(/\|\s*Pod\s*\|\s*4,5 m²\s*\|/);
  });

  it('keeps raw HTML as text', () => {
    const editor = load('- Napomena: <b>važno</b>\n');
    let bold = false;
    editor.state.doc.descendants((node) => {
      if (node.marks.some((m) => m.type.name === 'bold')) bold = true;
    });
    expect(bold).toBe(false);
    expect(editor.state.doc.textContent).toContain('<b>važno</b>');
  });
});
