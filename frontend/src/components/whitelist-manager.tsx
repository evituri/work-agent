'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Trash2 } from 'lucide-react';
import { useFormatter, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Textarea } from '@/components/ui/textarea';
import { api, errorCode, fieldErrors } from '@/lib/api/client';

const QUERY_KEY = ['admin', 'whitelist'];

/** Addresses separated by new lines, commas or spaces. */
export function splitAddresses(text: string): string[] {
  return text.split(/[\s,;]+/).map((s) => s.trim()).filter(Boolean);
}

type InvalidEmail = { email: string; code: string };

export function WhitelistManager() {
  const t = useTranslations('Whitelist');
  const tErrors = useTranslations('Errors');
  const format = useFormatter();
  const queryClient = useQueryClient();
  const [input, setInput] = useState('');
  const [invalid, setInvalid] = useState<InvalidEmail[]>([]);
  const [otherError, setOtherError] = useState<string | null>(null);

  const list = useQuery({
    queryKey: QUERY_KEY,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/admin/whitelist');
      if (!data) throw new Error(errorCode(error));
      return data.items;
    },
  });

  const add = useMutation({
    mutationFn: async (emails: string[]) => {
      const { data, error } = await api.POST('/api/admin/whitelist', { body: { emails } });
      if (data) return { data, emails };
      const bad = fieldErrors(error).flatMap((f) => {
        const match = /^emails\[(\d+)\]$/.exec(f.field);
        return match ? [{ email: emails[Number(match[1])], code: f.code }] : [];
      });
      throw Object.assign(new Error(errorCode(error)), { bad });
    },
    onSuccess: ({ data }) => {
      setInput('');
      toast.success(t('added', { count: data.added.length }));
      return queryClient.invalidateQueries({ queryKey: QUERY_KEY });
    },
    onError: (error: Error & { bad?: InvalidEmail[] }) => {
      if (error.bad?.length) setInvalid(error.bad);
      else setOtherError(error.message);
    },
  });

  const remove = useMutation({
    mutationFn: async (email: string) => {
      const { error, response } = await api.DELETE('/api/admin/whitelist/{email}', { params: { path: { email } } });
      if (!response.ok) throw new Error(errorCode(error));
      return email;
    },
    onSuccess: (email) => {
      toast.success(t('removed', { email }));
      return queryClient.invalidateQueries({ queryKey: QUERY_KEY });
    },
    onError: (error: Error) => toast.error(tErrors.has(error.message) ? tErrors(error.message) : tErrors('unknown_error')),
  });

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setInvalid([]);
    setOtherError(null);
    const emails = splitAddresses(input);
    if (emails.length) add.mutate(emails);
  }

  return (
    <div className="space-y-6">
      <form onSubmit={onSubmit} className="max-w-xl space-y-2">
        <Label htmlFor="whitelist-input">{t('input')}</Label>
        <Textarea
          id="whitelist-input"
          data-testid="whitelist-input"
          rows={4}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          aria-invalid={invalid.length ? true : undefined}
        />
        <p className="text-small text-muted-foreground">{t('inputHint')}</p>
        {invalid.map((item) => (
          <p key={item.email} data-testid="whitelist-error" data-code={item.code} data-email={item.email} role="alert" className="text-secondary text-destructive">
            {t('invalidEmail', { email: item.email })}
          </p>
        ))}
        {otherError && (
          <p data-testid="whitelist-error" data-code={otherError} role="alert" className="text-secondary text-destructive">
            {tErrors.has(otherError) ? tErrors(otherError) : tErrors('unknown_error')}
          </p>
        )}
        <Button type="submit" data-testid="whitelist-add" disabled={add.isPending}>
          {add.isPending ? t('adding') : t('add')}
        </Button>
      </form>

      <Table data-testid="whitelist-table">
        <TableHeader>
          <TableRow>
            <TableHead>{t('email')}</TableHead>
            <TableHead>{t('account')}</TableHead>
            <TableHead>{t('addedAt')}</TableHead>
            <TableHead>{t('addedBy')}</TableHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {list.data?.length === 0 && (
            <TableRow>
              <TableCell colSpan={5} className="text-muted-foreground">
                {t('empty')}
              </TableCell>
            </TableRow>
          )}
          {list.data?.map((entry) => (
            <TableRow key={entry.email} data-testid="whitelist-row" data-email={entry.email} data-has-account={String(entry.has_account)}>
              <TableCell>{entry.email}</TableCell>
              <TableCell>{entry.has_account ? t('hasAccount') : t('noAccount')}</TableCell>
              <TableCell>{format.dateTime(new Date(entry.added_at), { dateStyle: 'medium', timeStyle: 'short' })}</TableCell>
              <TableCell>{entry.added_by ?? ''}</TableCell>
              <TableCell className="text-right">
                <Button
                  variant="ghost"
                  size="sm"
                  data-testid="whitelist-remove"
                  onClick={() => remove.mutate(entry.email)}
                  disabled={remove.isPending}
                  aria-label={`${t('remove')} ${entry.email}`}
                >
                  <Trash2 />
                  {t('remove')}
                </Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
