import { redirect } from 'next/navigation';
import type { User } from './api/client';
import { getMe } from './api/server';

/** For logged-in pages: the user, or a redirect to the login page with `next`. */
export async function requireUser(locale: string, path: string): Promise<User> {
  const me = await getMe();
  if (!me) {
    const next = `/${locale}${path}`;
    redirect(`/${locale}/login?next=${encodeURIComponent(next)}`);
  }
  return me;
}
