@AGENTS.md

# Frontend (Next.js)

Project rules: `docs/prompt.md` section 3. This file: how to run and check.

1. Typecheck: `npx next typegen` once (route types are generated, not in git), then `npx tsc --noEmit`.

2. Tests: `npm test` (Node's built-in runner): `tests/lib.test.mjs` covers the helpers under `src/`;
   `tests/boundaries.test.mjs` checks the folder rules of item 6 on every import.

3. Build: `npm run build`. Dev server: `npm run dev`.

4. Don't commit a changed `package-lock.json` unless a dependency change was agreed.

5. Limits the server also checks (message length, word minimums) come from `me.limits` (`/auth/me`, from
   `config/*.ini`). Keep only a fallback number in the frontend, never a second source of truth.

6. Code is in feature folders. `npm test` checks these rules on every import (`tests/boundaries.test.mjs`):
   i.    Layers, one way only: `app` → `shells` (site and portal frames) → `features/<name>` → `shared`.
   ii.   Each feature has an `index.ts` (front door). Outside a feature, import its front door, or a file the front
         door re-exports (only the names it re-exports). Other files of a feature are private.
   iii.  No loop between features (A uses B and B uses A).
   iv.   A server file never takes a browser-only helper (from a `'use client'` file) through a front door.
   v.    A browser file (`'use client'`) imports the exact file of another feature, not its front door (types excepted),
         so a page never ships a whole feature for one helper.
   vi.   Inside a feature, its own files by relative path (`./api`).
   vii.  `package.json` has `"sideEffects": ["*.css"]`, so the bundler may drop any app file nobody uses a name from.
         Never import an app file only for its side effects (`import '@/shared/lib/x'`): call a function it exports,
         or add the file to `sideEffects`.
