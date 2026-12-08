'use client';

import { LogOut, Settings, Shield } from 'lucide-react';
import { useLocale, useTranslations } from 'next-intl';
import { Button } from '@/components/ui/button';
import { Link } from '@/i18n/navigation';
import { api } from '@/lib/api/client';

export function UserMenu({ email, isAdmin }: { email: string; isAdmin: boolean }) {
  const t = useTranslations('Header');
  const locale = useLocale();

  async function logout() {
    await api.POST('/api/auth/logout');
    window.location.assign(`/${locale}/login`);
  }

  return (
    <div data-testid="user-menu" className="flex items-center gap-1">
      <span data-testid="user-email" className="hidden px-2 text-secondary text-muted-foreground sm:inline">
        {email}
      </span>
      {isAdmin && (
        <Button variant="ghost" size="sm" asChild>
          <Link href="/admin" data-testid="nav-admin">
            <Shield />
            <span className="hidden md:inline">{t('admin')}</span>
          </Link>
        </Button>
      )}
      <Button variant="ghost" size="sm" asChild>
        <Link href="/settings" data-testid="nav-settings">
          <Settings />
          <span className="hidden md:inline">{t('settings')}</span>
        </Link>
      </Button>
      <Button variant="ghost" size="sm" onClick={logout} data-testid="logout-button">
        <LogOut />
        <span className="hidden md:inline">{t('logout')}</span>
      </Button>
    </div>
  );
}
