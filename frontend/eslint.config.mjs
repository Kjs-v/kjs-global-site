import { defineConfig, globalIgnores } from 'eslint/config';
import nextVitals from 'eslint-config-next/core-web-vitals';
import nextTs from 'eslint-config-next/typescript';

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // Turned down to "warn" for now: on the first run (Dec 2026) these two had 74 and 17 hits in older pages.
      // The app works; fixing them changes how pages load data, so we fix them a batch at a time in weekly
      // cleanup PRs, then set them back to "error". Follow-up list: docs/tempS.md.
      'react-hooks/set-state-in-effect': 'warn',
      'react-hooks/refs': 'warn',
    },
  },
  globalIgnores(['.next/**', '.next-*/**', 'out/**', 'build/**', 'next-env.d.ts']),
]);
