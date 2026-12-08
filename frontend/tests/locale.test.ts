import { describe, expect, it } from 'vitest';
import { pathWithLocale } from '@/lib/locale';
import { safeNext } from '@/lib/next-path';

describe('pathWithLocale', () => {
  it('swaps the language prefix and keeps the rest', () => {
    expect(pathWithLocale('/hr/admin/whitelist', 'en')).toBe('/en/admin/whitelist');
    expect(pathWithLocale('/en', 'hr')).toBe('/hr');
    expect(pathWithLocale('/', 'en')).toBe('/en');
  });
});

describe('safeNext', () => {
  it('accepts only paths on our own site', () => {
    expect(safeNext('/hr/settings')).toBe('/hr/settings');
    expect(safeNext('//evil.example')).toBeUndefined();
    expect(safeNext('https://evil.example')).toBeUndefined();
    expect(safeNext(['/a'])).toBeUndefined();
  });
});
