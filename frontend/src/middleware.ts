import createMiddleware from 'next-intl/middleware';
import { NextResponse, type NextRequest } from 'next/server';
import { LOCALE_COOKIE, defaultLocale, isLocale, routing } from './i18n/routing';

const handleI18nRouting = createMiddleware(routing);
const backendUrl = process.env.BACKEND_URL ?? 'http://backend:8000';

/** The logged-in user's saved language, if the request carries a valid session. */
async function savedLocale(request: NextRequest): Promise<string | null> {
  const session = request.cookies.get('session');
  if (!session) return null;
  try {
    const r = await fetch(`${backendUrl}/api/me`, {
      headers: { cookie: `session=${session.value}` },
      cache: 'no-store',
    });
    if (!r.ok) return null;
    return ((await r.json()) as { locale?: string }).locale ?? null;
  } catch {
    return null;
  }
}

export default async function middleware(request: NextRequest) {
  // `/` goes to the user's saved language, else the NEXT_LOCALE cookie, else hr.
  if (request.nextUrl.pathname === '/') {
    const fromUser = await savedLocale(request);
    const fromCookie = request.cookies.get(LOCALE_COOKIE)?.value;
    const locale = isLocale(fromUser) ? fromUser : isLocale(fromCookie) ? fromCookie : defaultLocale;
    const url = request.nextUrl.clone();
    url.pathname = `/${locale}`;
    return NextResponse.redirect(url);
  }
  return handleI18nRouting(request);
}

export const config = {
  // Everything except the API proxy, Next.js internals and files with an extension.
  matcher: ['/((?!api|_next|_vercel|.*\\..*).*)'],
};
