import { House } from 'lucide-react';
import { getTranslations } from 'next-intl/server';
import { Link } from '@/i18n/navigation';
import type { User } from '@/lib/api/client';
import { LanguageSwitcher } from './language-switcher';
import { UserMenu } from './user-menu';

export async function AppHeader({ user }: { user: User | null }) {
  const t = await getTranslations('Common');
  return (
    <header data-testid="app-header">
      <div className="mx-auto flex min-h-16 w-full max-w-page flex-wrap items-center justify-between gap-2 px-4 md:px-7">
        <Link
          href={user ? '/app' : '/'}
          className="flex min-h-11 items-center gap-2.5 text-card font-extrabold text-foreground no-underline hover:text-foreground"
        >
          <House className="size-6 text-primary" aria-hidden />
          {t('appName')}
        </Link>
        <div className="flex items-center gap-1.5">
          <LanguageSwitcher loggedIn={user !== null} />
          {user && <UserMenu email={user.email} isAdmin={user.roles.includes('admin')} />}
        </div>
      </div>
    </header>
  );
}
