// Design rule (docs/design.md): colours and sizes come only from the tokens in globals.css.
// An arbitrary Tailwind value is a utility with a bracketed value, e.g. `w-[13px]`, `bg-[#fff]`,
// `ring-[3px]`. Arbitrary variants such as `data-[state=open]:` or `[&_svg]:` select elements,
// they set no value, and stay allowed.
const ARBITRARY_VALUE = String.raw`/-\[[^\]]*\](?!:)/`;
const HEX_COLOUR = String.raw`/#[0-9a-fA-F]{3,8}\b/`;
const arbitraryMessage = 'No arbitrary Tailwind values (w-[13px], bg-[#…]): use the design tokens from globals.css.';
const hexMessage = 'No hex colours in components: use the design tokens from globals.css.';

export const designRules = {
  files: ['src/**/*.{ts,tsx}'],
  rules: {
    'no-restricted-syntax': [
      'error',
      { selector: `Literal[value=${ARBITRARY_VALUE}]`, message: arbitraryMessage },
      { selector: `TemplateElement[value.raw=${ARBITRARY_VALUE}]`, message: arbitraryMessage },
      { selector: `Literal[value=${HEX_COLOUR}]`, message: hexMessage },
      { selector: `TemplateElement[value.raw=${HEX_COLOUR}]`, message: hexMessage },
    ],
  },
};
