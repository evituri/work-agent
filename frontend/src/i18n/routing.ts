import { defineRouting } from 'next-intl/routing';

export const locales = ['hr', 'en'] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = 'hr';
export const LOCALE_COOKIE = 'NEXT_LOCALE';

export function isLocale(value: unknown): value is Locale {
  return typeof value === 'string' && (locales as readonly string[]).includes(value);
}

// Every page lives under a language prefix. The language comes only from the
// prefix: browser settings are ignored, and the NEXT_LOCALE cookie is written by the language
// switcher and read for `/` in the middleware, not by next-intl.
export const routing = defineRouting({
  locales,
  defaultLocale,
  localePrefix: 'always',
  localeDetection: false,
  localeCookie: false,
});
