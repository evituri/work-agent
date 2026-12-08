import path from 'node:path';
import { ESLint } from 'eslint';
import { describe, expect, it } from 'vitest';
import { designRules } from '../eslint.design-rules.mjs';

async function lint(code: string) {
  const eslint = new ESLint({
    cwd: path.resolve(__dirname, '..'),
    overrideConfigFile: true,
    overrideConfig: [
      { files: ['**/*.jsx'], languageOptions: { parserOptions: { ecmaFeatures: { jsx: true } } }, rules: designRules.rules },
    ],
  });
  const [result] = await eslint.lintText(code, { filePath: 'src/components/probe.jsx' });
  return result.messages.map((m) => m.message);
}

describe('the design lint rule', () => {
  it('rejects arbitrary Tailwind values and hex colours', async () => {
    expect(await lint('export const a = <div className="w-[13px]" />;')).toHaveLength(1);
    expect(await lint("export const b = 'bg-[#fff] p-4';")).toHaveLength(2);
    expect(await lint('export const c = `ring-[3px] ${1}`;')).toHaveLength(1);
    expect(await lint("export const d = '#1F5E4B';")).toHaveLength(1);
  });

  it('allows tokens and arbitrary variants', async () => {
    expect(await lint('export const a = <div className="bg-surface rounded-card data-[state=open]:flex [&_svg]:size-5" />;')).toEqual([]);
  });
});
