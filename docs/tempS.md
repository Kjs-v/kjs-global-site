# Session notes (Nishita)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Portal light / dark theme (13 Dec 2026, branch feat/portal-theme)

- What: a Light / Dark switch on the Profile page (right of the title) turns the whole staff portal dark.
- Decisions (Nishita, 13 Dec): saved on the account (`users.theme`, migration 0059), so it follows the person to
  every device; everyone starts on light; switch on/off in `config/portal.ini theme_toggle` (code default off).
- How: like the website's dark mode, one colour map instead of `dark:` classes in every page. Portal colours
  (`portal-*`) get night values in `shared/ui/tokens.css`; the old fixed classes (bg-white, text-slate-500…) are
  mapped in `app/globals.css`. Only with the new look on (`.portal-new`). Own class `portal-dark` and own browser key
  `kjs-portal-theme`, so the website's dark mode and the portal's never touch.
- No white flash: a script in the `(employee)` and `(admin)` layouts reads the browser copy before paint;
  `/auth/me` then confirms (PortalShell). Log out puts the page back to light for the next person.
- Tests: `backend/tests/test_portal_theme.py` (save, keep per account, refuse anything but light/dark, 401 without a
  session, the database check, audit row, switch live).
- Every light background class in the portal has a dark rule (scanned; `frontend/tests/portal-dark.test.mjs` fails if a
  new one is added without a dark rule). Still to do: a look at the pages in a browser once deployed.
