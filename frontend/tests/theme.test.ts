import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

const css = fs.readFileSync(path.resolve(__dirname, '../src/app/globals.css'), 'utf8');
const names = (prefix: string) => new Set([...css.matchAll(new RegExp(`--${prefix}-([a-z-]+?)(?:--[a-z-]+)?:`, 'g'))].map((m) => m[1]));

describe('the theme', () => {
  it('has no colour named like a text size, so text-<size> always sets the size', () => {
    const colours = names('color');
    expect([...names('text')].filter((size) => colours.has(size))).toEqual([]);
  });
});
