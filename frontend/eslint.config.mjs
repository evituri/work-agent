import { dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FlatCompat } from '@eslint/eslintrc';
import { designRules } from './eslint.design-rules.mjs';

const compat = new FlatCompat({ baseDirectory: dirname(fileURLToPath(import.meta.url)) });

const config = [
  { ignores: ['node_modules/**', '.next/**', 'next-env.d.ts', 'src/lib/api/schema.d.ts'] },
  ...compat.extends('next/core-web-vitals', 'next/typescript'),
  designRules,
];

export default config;
