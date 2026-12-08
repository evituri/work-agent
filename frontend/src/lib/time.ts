/** Moments closer than this to now read as "just now". */
const JUST_NOW_MS = 60_000;
/** Older than this, a date is shown instead of a relative time. */
const RELATIVE_LIMIT_MS = 7 * 24 * 60 * 60 * 1000;

export type WhenFormatter = {
  relativeTime: (date: Date, now: Date) => string;
  dateTime: (date: Date, options: { dateStyle: 'medium' }) => string;
};

/** "just now", "5 minutes ago", or a date for anything older than a week. */
export function formatWhen(value: string, now: Date, format: WhenFormatter, justNow: string): string {
  const date = new Date(value);
  const age = now.getTime() - date.getTime();
  if (age < JUST_NOW_MS) return justNow;
  if (age < RELATIVE_LIMIT_MS) return format.relativeTime(date, now);
  return format.dateTime(date, { dateStyle: 'medium' });
}
