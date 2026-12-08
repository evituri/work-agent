import type { ReactNode } from 'react';
// Fonts come from npm packages and are served by the app itself, so builds need no font download.
import '@fontsource-variable/manrope';
import '@fontsource/ibm-plex-mono/500.css';
import './globals.css';

// The <html> element is rendered by app/[locale]/layout.tsx, which knows the language.
export default function RootLayout({ children }: { children: ReactNode }) {
  return children;
}
