# Session notes (Nishita)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Auto Mailing inside the portal (branch feat/auto-mailing)

1. What it is: staff send bulk emails (catalogues, offers) from their own @kjsindia.com Gmail, so replies come
   back to them. The backend and database are a separate app ("KJS Mailing", repo Nishita-Shirvi/kjs_mailing),
   already live on the same VPS as its own Docker stack `kjs-mail` (code in /srv/kjs-mail/app, port 8100,
   own Postgres). Only the screens are in the portal.

2. What this branch changes (nothing else in the portal):

   i.    `frontend/src/features/mailing/`: new feature folder, a copy of the mailing app's screens. Front door
         `index.ts` exports `MailApp`. Its own scoped styles (`mailing.module.css`, all under one root class),
         its own calls to `/api/mail/*`, its own cookie (`kjs_mail_session`), its own Google sign-in. It doesn't
         use the portal's api, login or Firebase.

   ii.   `frontend/src/app/[locale]/(employee)/employee/mailing/page.tsx`: the page, inside the normal portal
         frame (sidebar, top bar).

   iii.  Employee dashboard (Today): an "Auto Mailing" button right of the greeting, opens /employee/mailing.

   iv.   `frontend/next.config.mjs`: `/api/mail/*` goes to the mail backend (`MAIL_API_URL`, default
         http://127.0.0.1:8100), above the `/api/*` rule. Needed on a PC only; on the server the host nginx does it.

   v.    `deploy/host-nginx/conf.d/kjs.conf`: the `location /api/mail/` block, the same as already live on the
         VPS (added 4 Dec, copy of the old file on the server: /etc/nginx/conf.d/kjs.conf.before-mail).

   vi.   `deploy/nginx/security-headers.conf`: `img-src` also allows https://mail.kjsindia.com (photos in the
         email preview) and https://lh3.googleusercontent.com (staff Google pictures).

3. Why no clash: no shared tables, ports, cookies, class names or routes. Nothing in the portal was called
   "mailing" before. The folder rules pass (`npm test`).

4. Not done (ideas): a module switch in `config/modules.ini` and a permission for Mailing (today every
   signed-in staff member can open the page; the mail backend itself only lets @kjsindia.com Google accounts in).
   A sidebar link could be added next to the button.

5. Checked: `npx tsc --noEmit` clean, `npm test` 148 pass, `npm run build` OK (route /employee/mailing).
   After `git pull` of main, `npm ci` was needed on this PC (main now uses the `three` package).

6. Testing on a PC: run the mail backend on port 8100 (auto_mailing repo, README), then `npm run dev` here and
   open /employee/mailing. Never send to real customers while testing ("Send test to me").

7. New terms for kb.md: "Auto Mailing", "mail backend (kjs-mail stack)".

## 7 Dec 2026: People & Hierarchy (the "Employees" window), 6 stacked PRs

1. What it is: "Employees" in the attendance page's bottom bar (after Shift Schedule). It opens a window with
   these tabs:
   - All employees
   - Employee tree
   - Department tree
   - Absent today
   - Upcoming birthdays
   - Manage

   In Manage the admin can:
   - place new joiners (department + "Reports to")
   - move people (a new department or a new manager)
   - tick "Can open Employees"
   - remove someone (their account is switched off and their team moves up)
   - restore someone

2. PRs, each stacked on the one before:
   - #209 keys, ini, switch, date of birth
   - #210 Manage API
   - #211 read API
   - #212 example data script (local only)
   - #213 frontend
   - step 6: edge cases (this branch)

   Merge them in that order.

3. Access:
   - `people.view` opens the window. `people.manage` opens it too and adds the Manage tab.
   - Both are ticked in the Permissions box at /admin/users/{id}.
   - Remove also needs `staff.approve`. Only an admin restores.

4. Config:
   - `config/people.ini`: departments, birthday_days, birthday_soon_days, name_max.
   - `people` in `modules.ini` is still OFF. Turn it on when Vineet agrees.

5. "Placed": the top is an admin with no manager. Everyone else must reach the top through active, placed
   managers and have a department from the list. Anyone else is listed under "Waiting to be placed".

6. Example tree on a PC: run `python -m app.seed_people_demo` (18 people), and `--remove` to take them out
   again. It refuses to run on production or when MONITORING_BASE_URL / MONITORING_API_KEY is set.

7. Step-6 edge cases found and fixed:
   - Someone with only `people.manage` could not open the window.
   - The date-of-birth "today" was taken in UTC; it is now IST.
   - The fixed 7-day "soon" now comes from people.ini.
   - Escape inside a picker closed the whole window.
   - Losing Manage access mid-session left an empty tab.

8. Left as known nits:
   - 29 Feb is shown as "Feb 29" in non-leap years.
   - The department tree's "Head" is chosen by name order.
   - The year of birth shows in audit rows and to admins (never in the Employees window).

9. New terms for kb.md: "Employees window", "placed / waiting to be placed", "Can open Employees".

## 2026-12-09 · Password eye button (branch feat/password-eye)

1. Every password box now has an eye button at its right end: click to show what you typed, click again to hide it.
   - Staff login page (Login and Sign up share one box).
   - Profile page › Change password (3 boxes, each with its own eye).
   - Left out on purpose: the mailing PIN box, and the admin "Add user" screen (its one-time password is meant to be seen).
2. New shared pieces: `shared/ui/PasswordInput.tsx` (the box + eye) and `shared/lib/password-toggle.ts` (what "shown"/"hidden" means).
   Two new icons in `icons.tsx`: `eye`, `eyeOff`. The eye is `type="button"`, so it never submits the form.
3. Tests: 2 new in `tests/lib.test.mjs` (passwordView). Our test runner can't click a page, so the logic sits in the helper.
4. Worked in a separate folder (`kjs-global-site-eye`, a git worktree) because `kjs-global-site` had uncommitted work on chore/ruff.

## ESLint for the frontend (branch chore/eslint, 10 Dec 2026)
1. Added `eslint` 9 + `eslint-config-next` 16 (dev only), `frontend/eslint.config.mjs`, `npm run lint`, and a lint step in CI.
2. First run: 114 problems (101 errors, 13 warnings) in 70 files. `--fix` could fix none of them.
3. Fixed the 10 small errors: quotes in text (`&apos;`), `require` -> `import` in tailwind.config.ts, the break clock
   (new `useNow()` in `shared/lib/now.ts` + `features/breaks/BreakTimer.tsx`), Showcase activity reads the clock once.
   Marked "on purpose" with an eslint comment: the plain `<a>` links in not-found.tsx and ErrorPanel.tsx (full page
   load after a crash), and the self-calling load() in features/monitoring/shared.tsx.
4. Now: 0 errors, 104 warnings.
5. Follow-up (weekly cleanup PRs, one batch each):
   - `react-hooks/set-state-in-effect` (74) and `react-hooks/refs` (17) are set to "warn" in eslint.config.mjs; set them
     back to "error" when they reach 0.
   - 11 unused variables, 1 exhaustive-deps, 1 unused-expressions warning.
   - Rewrite monitoring/shared.tsx load() so it needs no eslint-disable comment.
   - TodayCard's 30-second clock could use `useNow()` too.

## 2026-12-10 · Mailing: translate fixes (branch fix/mailing-translate-v2, replaces PR #35)

1. Only 4 files in `frontend/src/features/mailing` changed (copied from auto_mailing).
2. Clicking a language translates from whatever language the text is in (Telugu text + "English" gives English). Chrome's built-in language detector finds the current language; if Chrome has no direct pair, it goes through English.
3. A draft always brings back its language after a reload; the English text only when it was kept.
4. Server translation keeps the English copy only when the text really was English.
5. Editing the translated text (body or subject) drops the old English copy, so edits are never thrown away; the next language click translates the edited text.
6. Top bar shows initials instead of the Google photo (the live CSP blocks `lh3.googleusercontent.com`).
7. Chrome is asked only about languages its translator knows, so the 45 console warnings stop.
8. Noticed, not changed: the live CSP `img-src` lacks `https://mail.kjsindia.com`, so photos in the email preview don't show in the portal.
