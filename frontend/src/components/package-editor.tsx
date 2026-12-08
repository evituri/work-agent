'use client';

import { TableKit } from '@tiptap/extension-table';
import { Markdown } from '@tiptap/markdown';
import { EditorContent, useEditor, useEditorState, type Editor } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import { Bold, Heading2, List, ListOrdered, Table } from 'lucide-react';
import { Marked } from 'marked';
import { useTranslations } from 'next-intl';
import { useEffect } from 'react';
import { cn } from '@/lib/utils';

/**
 * Markdown parsing for the editor with raw HTML switched off: `<b>…</b>` in a document stays
 * text, as everywhere else in the app.
 */
export function markdownWithoutHtml(): Marked {
  const marked = new Marked();
  marked.use({
    tokenizer: {
      html: () => undefined,
      tag: () => undefined,
    },
  });
  return marked;
}

export function editorExtensions() {
  return [
    StarterKit.configure({ link: { openOnClick: false }, underline: false, heading: { levels: [1, 2, 3, 4] } }),
    TableKit.configure({ table: { resizable: false } }),
    // The type of `marked` is the default instance's; a separate instance has the same interface.
    Markdown.configure({ marked: markdownWithoutHtml() as unknown as never }),
  ];
}

function ToolButton({ label, active, onClick, children }: { label: string; active?: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        'flex size-11 items-center justify-center rounded-tile text-foreground hover:bg-surface-muted',
        active && 'bg-surface-muted',
      )}
    >
      {children}
    </button>
  );
}

function Toolbar({ editor }: { editor: Editor }) {
  const t = useTranslations('Package');
  const state = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      heading: e.isActive('heading'),
      bold: e.isActive('bold'),
      bulletList: e.isActive('bulletList'),
      orderedList: e.isActive('orderedList'),
      table: e.isActive('table'),
    }),
  });
  return (
    <div role="toolbar" aria-label={t('toolbar')} className="flex flex-wrap gap-1 border-b px-2.5 py-2">
      <ToolButton label={t('heading')} active={state.heading} onClick={() => editor.chain().focus().toggleHeading({ level: 2 }).run()}>
        <Heading2 aria-hidden className="size-5" />
      </ToolButton>
      <ToolButton label={t('bold')} active={state.bold} onClick={() => editor.chain().focus().toggleBold().run()}>
        <Bold aria-hidden className="size-5" />
      </ToolButton>
      <ToolButton label={t('bulletList')} active={state.bulletList} onClick={() => editor.chain().focus().toggleBulletList().run()}>
        <List aria-hidden className="size-5" />
      </ToolButton>
      <ToolButton label={t('orderedList')} active={state.orderedList} onClick={() => editor.chain().focus().toggleOrderedList().run()}>
        <ListOrdered aria-hidden className="size-5" />
      </ToolButton>
      <ToolButton
        label={t('table')}
        active={state.table}
        onClick={() => editor.chain().focus().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}
      >
        <Table aria-hidden className="size-5" />
      </ToolButton>
    </div>
  );
}

type Props = {
  content: string;
  onChange: (markdown: string) => void;
  disabled?: boolean;
};

/** The rich-text editor for a package document (headings, lists, bold, tables); edits markdown. */
export function PackageEditor({ content, onChange, disabled = false }: Props) {
  const editor = useEditor({
    extensions: editorExtensions(),
    content,
    contentType: 'markdown',
    immediatelyRender: false,
    editable: !disabled,
    editorProps: { attributes: { class: 'doc min-h-64 px-5 py-5 outline-none md:px-7.5 md:py-6' } },
    onUpdate: ({ editor: e }) => onChange(e.getMarkdown()),
  });

  useEffect(() => {
    editor?.setEditable(!disabled);
  }, [editor, disabled]);

  return (
    <div
      data-testid="package-editor"
      className="flex flex-col overflow-hidden rounded-card bg-surface focus-within:outline-2 focus-within:-outline-offset-2 focus-within:outline-primary"
    >
      {editor && <Toolbar editor={editor} />}
      <EditorContent editor={editor} />
    </div>
  );
}
