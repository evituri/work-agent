import { getFormatter, getTranslations } from 'next-intl/server';
import { Forbidden } from '@/components/forbidden';
import { Button } from '@/components/ui/button';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Link } from '@/i18n/navigation';
import { serverApi } from '@/lib/api/server';
import { requireUser } from '@/lib/auth';

export default async function AdminPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const user = await requireUser(locale, '/admin');
  if (!user.roles.includes('admin')) return <Forbidden />;

  const t = await getTranslations('Admin');
  const tHeader = await getTranslations('Header');
  const format = await getFormatter();
  const { data } = await (await serverApi()).GET('/api/admin/users');
  const users = data?.items ?? [];

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-page font-extrabold">{t('title')}</h1>
        <Button asChild variant="outline">
          <Link href="/admin/whitelist" data-testid="admin-nav-whitelist">
            {t('whitelist')}
          </Link>
        </Button>
      </div>
      <Table data-testid="admin-users-table">
        <TableHeader>
          <TableRow>
            <TableHead>{t('email')}</TableHead>
            <TableHead>{t('name')}</TableHead>
            <TableHead>{t('roles')}</TableHead>
            <TableHead>{t('language')}</TableHead>
            <TableHead>{t('createdAt')}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {users.map((u) => (
            <TableRow key={u.id} data-testid="admin-user-row" data-id={u.id} data-email={u.email} data-roles={u.roles.join(',')}>
              <TableCell>{u.email}</TableCell>
              <TableCell>{u.name ?? ''}</TableCell>
              <TableCell>{u.roles.map((r) => t(`roleNames.${r}`)).join(', ')}</TableCell>
              <TableCell>{tHeader(`languages.${u.locale}`)}</TableCell>
              <TableCell>{format.dateTime(new Date(u.created_at), { dateStyle: 'medium', timeStyle: 'short' })}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  );
}
