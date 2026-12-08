import { useTranslations } from 'next-intl';
import type { FactSource } from '@/lib/api/client';
import { cn } from '@/lib/utils';

// Different in shape, not only colour (design.md): filled, solid, or a dashed outline.
const LOOK: Record<FactSource, string> = {
  stated_by_client: 'bg-primary-soft text-primary-soft-foreground px-2 py-0.5',
  measured: 'bg-primary text-primary-foreground px-2 py-0.5',
  estimated_from_photos: 'border border-dashed border-muted-foreground text-foreground px-1.5',
};

export const SOURCES: FactSource[] = ['stated_by_client', 'measured', 'estimated_from_photos'];

export function SourceTag({ source, short = false, className }: { source: FactSource; short?: boolean; className?: string }) {
  const t = useTranslations('Sources');
  return (
    <span
      data-source={source}
      className={cn('inline-flex w-fit items-center rounded-pill text-tag font-semibold whitespace-nowrap', LOOK[source], className)}
    >
      {short ? t(`short.${source}`) : t(source)}
    </span>
  );
}
