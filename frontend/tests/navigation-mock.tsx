import type { AnchorHTMLAttributes, ReactNode } from 'react';
import { vi } from 'vitest';

/** Replaces next-intl's navigation (which needs the Next.js router) with plain links and spies. */
export const router = { push: vi.fn(), replace: vi.fn() };

type Href = string | { pathname: string; query?: Record<string, string | number> };

function toUrl(href: Href): string {
  if (typeof href === 'string') return href;
  const query = new URLSearchParams(Object.entries(href.query ?? {}).map(([k, v]) => [k, String(v)])).toString();
  return query ? `${href.pathname}?${query}` : href.pathname;
}

export const navigationMock = {
  Link: ({ href, children, ...props }: { href: Href; children?: ReactNode } & AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a href={toUrl(href)} {...props}>
      {children}
    </a>
  ),
  useRouter: () => router,
  usePathname: () => '/projects/p1/packages/k1',
  redirect: vi.fn(),
  getPathname: vi.fn(),
};
