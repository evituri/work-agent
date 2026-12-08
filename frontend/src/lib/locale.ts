import { LOCALE_COOKIE, isLocale, type Locale } from '@/i18n/routing';

/** Remembers the chosen language for `/`. */
export function setLocaleCookie(locale: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=31536000; samesite=lax`;
}

/** The same path under another language prefix. */
export function pathWithLocale(pathname: string, locale: Locale): string {
  const parts = pathname.split('/');
  if (isLocale(parts[1])) {
    parts[1] = locale;
    return parts.join('/');
  }
  return `/${locale}${pathname === '/' ? '' : pathname}`;
}
