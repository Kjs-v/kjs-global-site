@AGENTS.md

# Frontend (Next.js)

Project rules: `docs/prompt.md` section 3. This file: how to run and check.

1. Typecheck: `npx next typegen` once (route types are generated, not in git), then `npx tsc --noEmit`.

2. Tests: `npm test` (Node's built-in runner) runs every `tests/*.test.mjs`. The helpers under `src/` are covered
   by one file per area (`links`, `api`, `permissions`, `monitoring`, `notices`, `site`, `site-pages`, `forms`,
   `admin`, `tickets-leads`, `mailing`), all sharing the harness in `tests/_load.mjs`; run one alone with
   `node --test tests/<file>`. `tests/boundaries.test.mjs` checks the folder rules of item 6 on every import.

3. Build: `npm run build`. Dev server: `npm run dev`. Lint: `npm run lint` (ESLint; errors fail CI).

4. Don't commit a changed `package-lock.json` unless a dependency change was agreed.

5. Limits the server also checks (message length, word minimums) come from `me.limits` (`/auth/me`, from
   `config/*.ini`). Keep only a fallback number in the frontend, never a second source of truth.

6. Code is in feature folders. `npm test` checks items i to vii on every import (`tests/boundaries.test.mjs`):
   i.    Layers, one way only: `app` → `shells` (site and portal frames) → `features/<name>` → `shared`.
         (`src/i18n/` and `src/proxy.ts` sit outside the layers and aren't checked.)
   ii.   Each feature has an `index.ts` (front door). Outside a feature, import its front door, or a file the front
         door re-exports (only the names it re-exports; `export *` makes the named exports public, never the
         default). Other files of a feature are private.
   iii.  No loop between features (A uses B and B uses A). Type-only imports don't count: they vanish at build.
   iv.   A server file never takes a plain value from another feature's `'use client'` file (through its front door
         or directly): on the server it is a client reference. Components (capitalised functions) are fine; a context,
         a constant or a helper is a plain value. Browser or server is decided by a file's own `'use client'` line.
   v.    A browser file (`'use client'`) imports the exact file of another feature, not its front door (types excepted),
         so a page never ships a whole feature for one helper.
   vi.   Inside a feature, its own files by relative path (`./api`).
   vii.  No new code in `src/lib` or `src/components` (gone): use `features/`, `shells/` or `shared/`.
   viii. Not checked by the test: `package.json` has `"sideEffects": ["*.css"]`, so the bundler may drop any app file
         nobody uses a name from. Never import an app file only for its side effects (`import '@/shared/lib/x'`):
         call a function it exports, or add the file to `sideEffects`.
