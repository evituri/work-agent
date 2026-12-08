import type { NextConfig } from 'next';
import createNextIntlPlugin from 'next-intl/plugin';

const backendUrl = process.env.BACKEND_URL ?? 'http://backend:8000';

const nextConfig: NextConfig = {
  // The browser sees one origin: /api/* is forwarded to the backend.
  async rewrites() {
    return [{ source: '/api/:path*', destination: `${backendUrl}/api/:path*` }];
  },
};

export default createNextIntlPlugin('./src/i18n/request.ts')(nextConfig);
