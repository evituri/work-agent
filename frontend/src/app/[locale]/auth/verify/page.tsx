import { VerifyLogin } from '@/components/verify-login';
import { safeNext } from '@/lib/next-path';

type Props = { searchParams: Promise<{ token?: string | string[]; next?: string | string[] }> };

export default async function VerifyPage({ searchParams }: Props) {
  const { token, next } = await searchParams;
  return (
    <section className="mx-auto max-w-sm py-8">
      <VerifyLogin token={typeof token === 'string' ? token : undefined} next={safeNext(next)} />
    </section>
  );
}
