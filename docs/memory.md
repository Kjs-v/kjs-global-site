# Memory: KJS India Platform

The project's long-term memory: short facts, rules and decisions.

Anyone joining (person or AI) reads this first.

Last updated: 15 Dec 2026.

Don't know a word in here? Search for it in `kb.md` (Ctrl + F).



---------------------------------------------------------------------------------------------------

## 1. The project in short

1. Client

   i.    KJS India Pvt. Ltd. Makes coffee, tea, health drinks and confectionery for other brands
         (co-manufacturing and private label).
   ii.   Factory: IDA Pashamylaram, Hyderabad. Website: www.kjsindia.com
   iii.  Sells B2B only: retailers, distributors, importers, brands. Bulk and export.


2. What we are building: one platform with three parts

   i.    Public website, with Koko the AI assistant.
   ii.   Employee portal.
   iii.  Admin console.
   iv.   Stage 2 (2027) adds buyer intelligence and outreach.


3. Team

   i.    Vineet Pandey (developer, lead) and one fresher teammate, working with an AI coding assistant.
   ii.   A senior friend reviews big decisions when asked.


4. Dates

   i.    Phase 1 (all features): 26 Oct to 7 Nov 2026.  Done early, on 24 Oct.
   ii.   Production, real data, UAT: 9 Nov to early Dec.
   iii.  Go-live: Tue 1 Dec 2026 (done; moved from 11 Dec, decision 63).


5. Status (10 Dec)

   i.    Live since 1 Dec at https://twins.kjsindia.com (Hostinger VPS, `deploy/README.md`).
   ii.   What is done and what is next: `track.md` section 1 (kept up to date there, not here).


6. Repo

   i.    https://github.com/Kjs-v/kjs-global-site since 9 Dec 2026 (PR numbers started again at #1). Public for now,
         to be made private again (backlog R145).
   ii.   Before 9 Dec: https://github.com/vineet110/kjs_m (git remote `old-kjs_m`; PRs up to #218).
   iii.  Local copy: wherever you cloned it (each person's folder differs).



---------------------------------------------------------------------------------------------------

## 2. Which file to read for what

1. Where we are and what is next: `track.md` (the live list)

2. Go-live checklist (history, mostly done): `checklist.md`

3. Blockers, decisions, guesses to review, inputs from KJS: `backlog.md`

4. What "done" means: `goal.md`

5. A word or tool you don't know: `kb.md`

6. How to work with the AI assistant, and the project rules: `prompt.md`

7. Simple version for the KJS team: `trackEXP.md`

8. What we learned each day: `learning/learning-log.md`

9. The master plan (source of the 2-week plan): `research/source/master-build-prompt.pdf`

10. Whole-repo code review and its fix list (29 Oct): `codeReview.md`

11. Tools we use now, and ideas for later: `tools.md`

12. How to find a bug step by step: `debugging.md`

13. Session notes before they are folded in: `tempV.md` (Vineet), `tempS.md` (Nishita), `tempK.md` (Kunal)



---------------------------------------------------------------------------------------------------

## 3. Stack (what we actually use)

1. Website and portal screens

   i.    Next.js 16 (App Router, React 19), TypeScript, Tailwind CSS 3, next-intl 4 (English only for now).
   ii.   Charts are drawn by our own code (no chart package).


2. API (backend)

   i.    FastAPI on Python 3.12.
   ii.   SQLAlchemy 2 (async) with asyncpg, Alembic for migrations, Pydantic v2.
   iii.  Python's own `logging`, writing JSON lines.


3. Database

   i.    PostgreSQL. Neon (free, cloud) during development, in Singapore since 28 Oct (was US). Production: Postgres 17
         next to the app on the Hostinger VPS (decision 62).
   ii.   Tests use a throwaway Postgres in Docker (port 5433). They never touch Neon.


4. Files

   i.    Never stored in the database.
   ii.   A local folder in development, Cloudflare R2 in production (code ready, needs keys).


5. Background jobs

   i.    A small loop inside the API process (`app/jobs/runner.py`). No Redis, no Celery, no separate worker.


6. AI (Koko)

   i.    Groq, model `openai/gpt-oss-120b`, behind the `LLM_PROVIDER` setting.


7. Email

   i.    Plain SMTP (Python's `smtplib`). Skipped until SMTP details are in `.env`.


8. Settings

   i.    Secrets in `.env` (never committed).
   ii.   Tunable numbers and feature switches in `config/*.ini`. They apply within seconds, no restart.


9. Production: live on a Hostinger VPS at https://twins.kjsindia.com (decision 62)

   i.    Docker Compose on the VPS: Postgres 17, API, website, nginx (the setup in `deploy/`).
   ii.   `deploy.sh` to update, `backup.sh` nightly, `restore.sh`. Guide: `deploy/README.md`.



---------------------------------------------------------------------------------------------------

## 4. Decisions

1. 15 Oct. Postgres for the job queue instead of Redis / Celery.

2. 15 Oct. Auto-assign hands out work in small batches (next batch when the last one is done).

3. 23 Oct. Next.js (D1).

4. 23 Oct. English only at launch (D2).

5. 23 Oct. The visitor form appears only on actions, not on browsing (D3).

6. 23 Oct. Koko on Groq for now, behind a provider switch (D4).

7. 23 Oct. Roles: admin and employee only. Routes check permissions (D5). Replaced 3 Dec by decision 72 (real roles).

8. 23 Oct. Our own charts from real data only. Superset later, maybe (D6).

9. 23 Oct. Domain decided at deployment (D7). Now https://twins.kjsindia.com (decision 62).

10. 23 Oct. Timeline approved: go-live 11 Dec, latest 18 Dec (D8). Moved to 1 Dec (decision 63); went live 1 Dec.

11. 23 Oct. Neon for development, company server later (D15). Files on Cloudflare R2 (D16).

12. 23 Oct. Passwords with scrypt (built into Python). Sessions are random tokens stored in the database, not JWT.
    Zero new packages. Passwords replaced by Firebase on 14 Nov (decision 52); sessions unchanged.

13. 23 Oct. Neon CLI, Neon Auth and Neon storage are NOT used. Only the connection string.

14. 23 Oct. No made-up products or prices on the site.

15. 24 Oct. New plan: Phase 1 in 2 weeks, one simple list (`checklist.md`).

16. 24 Oct. (REPLACED: `docs/` is committed now, see `prompt.md` section 4 rule 3) `docs/` is not committed to
    git. It lives only on this PC.

17. 24 Oct. Every guess we make goes into `backlog.md` section 3, so it can be checked later.

18. 24 Oct. Commits and pull requests never mention the AI assistant.

19. 27 Oct. Products come from the KJS catalogue PDF (seeded by `app/seed_catalogue.py`), pictures cut from
    the PDF until KJS sends originals. Home page laid out like a B2B marketplace (Alibaba-style layout,
    KJS branding).

20. 2 Nov. "Broker" is shown as "Referral partner"; the saved value stays `broker` (no migration). Labels in
    `frontend/src/features/partners/partners.ts` and `content_service.PARTNER_LABELS`, kept equal by a test.

21. 2 Nov. Best seller stays a tick box per product. Offer % is optional per product, 1 to 90, shown as
    "Up to X% OFF" (migration 0012). Both show nothing until staff set them (KJS approval: backlog R31, R32).

22. 2 Nov. Phone and country pickers (Nishita): flags as SVG files in `public/flags` (flag-icons 7.2.3, MIT,
    no package), India first and the last pick remembered on the device, country from the list only, the
    phone code follows the country, a light phone check (optional +, 0-9, spaces, - ( ), 6 to 15 digits)
    in one `Phone` type (`schemas/common.py`). Phones and countries are saved as text, like before.

23. 3 Nov. Staff portal colours: charcoal (`ink`) + gold on a warm page (`paper`), from the logo. Green only
    where it means "good". Replaced 10 Dec by the new portal look (decision 79: navy + gold).

24. 3 Nov. Product edits (PATCH) change only the fields sent (`ProductPatchIn`, `exclude_unset`).

25. 5 Nov. Public site: headings in Plus Jakarta Sans (`next/font/google`, no new package), only inside the
    `site-public` class, so the staff portal is unchanged. Gold / charcoal replace forest green on the home page,
    the bottom enquiry box and Koko. Tea is hidden on the home and products pages (`HIDDEN_CATEGORIES` in
    `features/catalogue/catalogue.ts`); it stays in the database and `/categories/tea` still opens. Tea part replaced by
    decision 58 (18 Nov).

26. 5 Nov. "Let's connect" WhatsApp popup on public pages only: up to 3 per visit, 8 s, 30 s and 60 s apart (fixed,
    as asked), each wait starting when the last popup is gone. Stops once someone clicks WhatsApp or asks for a
    quote; never over the enquiry form, quick view or open Koko chat. State in `sessionStorage` (`kjs-connect`).
    Switch: `connect_popup` in `config/features.ini` (shown unless `false`). Removed at go-live with the old site
    (#192, decision 71).

27. 7 Nov. Contacts = leads of one person, worked out on each load (not saved): two leads are one person when
    they share the full phone number (every digit, country code included) OR the email, also through a third
    lead (`group_contacts` in `lead_service.py`). A number saved without a code doesn't join the same number
    with +91.

28. 6–7 Nov. User Creation Form: accounts made by an admin are active at once, with a one-time password shown
    once. Only an admin gives the admin role or edits accounts; only an admin changes an admin's photo.
    "Reporting to" is optional (empty = top of the chain) and can't make a loop.

29. 7 Nov. Task due times are typed and read in IST (`+05:30`), whatever the computer's time zone.

30. 7 Nov. Attendance page uses only the portal sidebar: the four views are in the ••• menu, Leave Applications /
    Regularization / Reports / Shift Schedule and "+ Apply Leave" in a white bar at the bottom.

31. 7 Nov. Background jobs: each service registers its own with `@job`, and `main.py` imports those services.
    `app/jobs/__init__.py` imports nothing (importing them there made a loop that broke `python -m app.seed`).

32. 6 Nov. Website pictures (`images/`, `flags/`) are served from the PUBLIC R2 bucket `kjs-site-assets`, set by
    `NEXT_PUBLIC_ASSET_BASE` (frontend build) = `ASSET_BASE_URL` (`deploy/.env`); empty = `public/` as before.
    `asset(path)` in `shared/lib/assets.ts` adds the address. Staff and order board files stay in the PRIVATE
    `kjs-prod-files` and open through the app with 5-minute signed links. Replaces backlog R44 iv.

33. 7 Nov. Order board people: the owner is whoever created the board. The owner or `boards.manage` adds and
    removes people, changes a step's people and its head (★), finishes the board and approves file deletes.
    Everyone on the board sees it, ticks checklists and uploads files. Only a step's people, the owner or
    `boards.manage` mark that step done. Every step keeps at least 1 person. Removing someone ends their access
    only: files and history stay, their open tasks on the board are closed with a note (never deleted).

34. 7 Nov. File deletes: an owner type can name its own approvers (`register_owner(..., approvers=)`); for a
    board, its owner. `files.approve` still can. Nobody approves their own delete request.

35. 7 Nov. File preview: `GET /files/{id}/view` sends the file through our API (never an R2 link), inline,
    never cached, nosniff. A real PDF may only be framed by our pages; everything else is sandboxed. Excel and
    CSV with `xlsx` 0.20.3 from cdn.sheetjs.com (npm's 0.18.5 has known bugs), Word with `mammoth`; both load
    only when such a file is opened. Limits: 10 MB, 1000 rows, 50 columns.

36. 7 Nov. A board's History tab is read from the audit log (nobody can edit it). Everyone on the board reads it.

37. 7 Nov. Editing a board's plan (dates, split, steps): anyone on the board while it is unlocked; only the
    owner or `boards.manage` when the owner has locked it. Only steps that haven't started can be moved or
    removed; a removed step's checklist is deleted (History keeps a copy) and its tasks closed with a note.
    Only the owner brings new people onto the board, also through a new step. An older draft is refused (409).

38. 8 Nov. Migrations: before writing one, take the next free number and tell the other person at once. For a
    manual `alembic` command, set BOTH `DATABASE_URL` and `MIGRATION_DATABASE_URL`, because `.env` points the
    second at Neon and Alembic prefers it (kb: "Alembic / migration"). Tests already override both.

39. 9 Nov. Off-site backup: the R2 bucket `kjs-bkp-prod`, with its OWN token in `deploy/.env.backup` (never in
    `.env`, so the running app never has it). Every night `backup.sh` sends the database backup encrypted
    (`openssl`, AES-256, `BACKUP_PASSPHRASE`) and copies new uploads (`app/backup_r2.py`). Uploads that
    disappear or are rewritten, and the database backups, stay 30 days (Vineet's decision: the live app
    deletes at once, the backups keep 30 days). Backups taken by a restore or a deploy never go off-site.

40. 9 Nov. Attendance hours always come from the punches. Approving a correction moves the day's first
    check-in (and last check-out, if given); breaks stay breaks. Check-in and check-out lock the day's row
    (a double tap stores one punch).

41. 9 Nov. The running API never holds the database superuser password, the migration address or the tunnel
    token: `docker-compose.prod.yml` blanks them for the backend. `deploy.sh` and `restore.sh` pass
    `MIGRATION_DATABASE_URL` to the migration step only; in production Alembic refuses without it.

42. 9 Nov. The health check is `/healthz` (Next.js -> API -> database, no cache), not `/` (the home page's
    `loading.tsx` answers 200 even when the page fails). `deploy.sh` and the Docker HEALTHCHECK use it.

43. 9 Nov. Rate limits count a whole IPv6 /64 as one visitor. The per-network login limit counts only wrong
    passwords (100 per 15 min); sign-ups 30 per network per hour (`config/app.ini`). A network where the
    person logged in during the last 30 days can't be locked by strangers: every login writes an
    `auth.login_ok` audit row (hashed network), and the check reads it. Since Firebase (decision 52) it
    counts bad sign-in tokens; wrong passwords are blocked by Firebase.

44. 9 Nov. A feature switched off in `config/features.ini` also refuses its API (404 `feature_off`).
    Disabling an account gives its open batch's unfinished buyers back (batch "returned"). The offer and
    user edits change only the fields sent. Screens (PR #41): reads give up after 20 s; saves wait 90 s and
    say "may have been saved, refresh to check" when there is no clear answer.

45. 9 Nov. Koko sends the AI only the products that matter, never the whole catalogue (PR #50): the viewed
    product, then products the visitor's last 3 messages name, then the page's category; max 8, prompt about
    2,000 tokens (a test guards the size). On product and category pages the first reply carries a catalogue
    card from the database (backlog A92). Cards, not a PDF per category. Groq's free tier: backlog R52.

46. 10 Nov. Config values changed on purpose (Nishita, PR #56): SLA escalation grace 10 -> 30 minutes, one
    batch a day per person (was 3), background jobs off (`jobs_enabled = false`: no SLA alerts, board alerts
    or auto-assign until switched back on). Back on 11 Dec (#45, decision 84). Tests that depend on a config value pin it themselves (env
    `KJS__SECTION__KEY` + `ini.reload_now()`), so tuning `config/` never breaks CI.

47. 10 Nov. The portal is released in phases with `config/modules.ini` (Nishita, PRs #58, #60): each area is `on`,
    `admin` (admins only) or `off`. Off hides the area everywhere (sidebar, typed-in address, API 404
    `module_off`, files, its job, shared pages, notification and email links); no data is deleted. Areas:
    batches, order_boards, attendance, website_admin, analytics, alerts, audit, chat, site_insights, monitoring,
    breaks, website_builder, roles, people, tickets (11 Dec, decision 81; lead_harvester went with the harvester, decision 77). Always on:
    Leads (website enquiries must never pile up unseen), Tasks, My day, Profile, Approvals, Manage users,
    Overview, Settings, Holidays. Today all are `on` (batches and order_boards since 11 Dec, #45) (`config/modules.ini`). Rule: batches needs attendance. A new API route must get an area or be listed as always
    on (a test fails otherwise). Code: `backend/app/core/modules.py`, `frontend/src/shared/lib/modules.ts` (keep
    their page lists in step). For now only `on` and `off` are used: `admin` has an open issue (backlog R55).

48. 10 Nov. KJS Chat (PR #55): every logged-in staff member can chat with anyone; no new permission and no
    on/off switch in `features.ini` (it is an area in `modules.ini`). Every message is saved first; the
    WebSocket only pushes events after the save is committed, so someone offline loses nothing. The hub is a
    list in the API's memory (one API process; with several, Postgres LISTEN/NOTIFY, no new library). The
    socket re-checks the session every 30 s and checks the Origin header. Calls (Jitsi) only after asking.
    Guesses: `backlog.md` A93-A99.

49. 10 Nov. Lead Harvester safety (PR #62): a source's API key must be a server setting named `HARVEST_...`
    (never typed on the screen), sent only to that source's own host over https. Every fetch goes through
    `safe_get()` (`harvest_net.py`): https only, public addresses only, redirects checked one by one. Only
    `assign.manage` (admins) can add and run sources. Plain http for one feed: `HARVEST_ALLOW_HTTP_HOSTS`.
    Removed 4 Dec with the harvester (decision 77); the code is in git history.

50. 13 Nov. Staff management (PR #76): rejecting a sign-up needs a reason; a rejected person can't log in
    and only an admin can approve them later. Job title is a label only (no rights), picked from
    `job_titles`. Permissions are set per person by an admin (`leads.view` always stays). One update check
    (`GET /employee/updates`) every 30 s per visible tab replaces the separate timers.

51. 14 Nov. Migrations and deploys: Render deploys `main` on merge but never runs migrations, so whoever
    merges a PR with a new migration runs `alembic upgrade head` on Neon right away. Two open PRs must not
    build on the same migration: the one merged second changes its `down_revision` before merging (check
    `alembic heads` = one). Accepted on purpose (Vineet): `password_changed()` does not check
    `email_verified` like `login()` does. Firebase password policy: at least 10, enforced in the console.
    Update: Render and Neon were replaced by the VPS (decision 62); there `deploy/deploy.sh` runs the
    migrations itself on every deploy. The `down_revision` rule still holds.

52. 13–14 Nov. Staff log in through Firebase Authentication (Kunal, PR #77). The browser signs in with
    Firebase and sends its ID token to `POST /auth/login`; the API checks it (`core/firebase.py`,
    firebase-admin) and starts the usual `kjs_session`, then the browser signs out of Firebase. Roles,
    permissions and approval are unchanged. We never store passwords; forgot password is Firebase's own email.
    Old accounts are not imported: signing up again with the same email links the old row (history kept).
    A password change or reset ends other sessions (`users.firebase_valid_after`, checked at most every
    5 min in `session_user()`; Google down = nobody logged out). Google errors = 503, never 500. Email
    verification rules are off for now (Kunal: add after testing). Local and Playwright use a separate
    Firebase project, never the live one. Migrations 0024, 0025.

53. 13 Nov. Lead files and reading leads from files (Nishita, PRs #74, #78): leads use the same file system
    as order boards and products. Every upload must really be what its name says and be whole
    (`services/file_check.py`, Python's own tools; error `file_broken`). Excel / CSV is read as values only
    (no formulas, `defusedxml`), with row, column and cell limits, and never logged. Bulk import saves all
    ticked rows or none, max 500 rows (more = refused, never cut). File columns we have no field for go to
    `leads.extra` ("Extra Info", migration 0022) only after the person picks Add.

54. 14 Nov. Complaints ("Report a problem", Nishita, PR #80): staff report a bug, issue or suggestion from any
    portal page; saved in the database only (no email yet). Admins with `staff.approve` read them at
    `/admin/complaints`. The page path is saved, never a full link; the audit row never has the text.
    Migration 0026. Guesses: `backlog.md` A100-A103.

55. 17 Nov. Email checks are OFF until our own server (Vineet, PR #87): `config/app.ini`
    `require_verified_email = false`, because Firebase's "verify your email" emails fail. No more Firebase or
    Render work; it resumes on the VPS (`backlog.md` R68). An account made through sign-up and approved by an
    admin logs in without a verified email; linking an OLD account still needs one. Accepted risks: someone
    can sign up with a colleague's email (the admin calls the person before approving); old accounts can't
    link until email works. The admin `vineet@kjsindia.com` was marked verified by hand (Firebase Admin SDK,
    `email_verified=True`) and is linked.
    Update 28 Nov: back ON (`require_verified_email = true`, #150), before SMTP: few staff, so verify mails
    in spam are manageable (staff are told to check spam). Live from the 30 Nov staff reset (decision 64).

56. 18 Nov. Config per feature (Vineet, PR #91): every tunable number lives in `config/<feature>.ini` (one
    file per feature, all in the repo-root `config/` folder, which the VPS mounts read-only; edits apply in
    about 3 s). Each key has a default (the old value) and min/max bounds; a bad value is refused and the last
    good config stays. Code reads `cfg().<feature>.<key>` when it uses it, never a module constant. Security
    limits (zip-bomb sizes, sign-in windows, redirect caps) and chat connection timings stay in code on
    purpose. Limits the portal also checks come from `/auth/me` `limits`. Rules: `prompt.md` section 3,
    rules 11 and 13 (new feature checklist). Job settings can also be set in the portal (decision 85).

57. 18 Nov. We stay on Postgres (Vineet): JSONB, `ON CONFLICT`, partial indexes, advisory locks and
    `SKIP LOCKED` are fine inside services. Moving to another Postgres (Neon, VPS, RDS) = change
    `DATABASE_URL` only. No layer for other kinds of database. `prompt.md` section 3 rule 12; backlog R86.

58. 18 Nov. Categories are shown and hidden in Admin > All Products (Nishita, PR #97): `PATCH
    /admin/categories/{id}` changes only `is_active` (`catalog.edit`, audit `category.updated`). A hidden
    parent hides its subcategories, worked out when reading (`catalog_service.hidden_slugs`), so each keeps its
    own switch. Hidden = off the public lists, category and product pages (404), sitemap and Koko. Admin can
    still add and edit products in a hidden category. Tea is hidden by migration 0030 (data only, runs before
    the new code); `HIDDEN_CATEGORIES` is gone. Replaces the Tea part of decision 25.

59. 18 Nov. Coffee-only mode (Nishita, PR #99): when Coffee is the only top-level category shown, the site
    follows by itself (`coffeeOnly` in `features/catalogue/catalogue.ts`): coffee banners, pictures, "Popular", search hint,
    and the `coffee.*` texts from Admin > Website (hero text, Google title and description). Footer, Google
    company description and Koko name only the categories shown; Koko's facts say `{product_areas}` (the old
    full list in facts saved in Admin is swapped too). Showing the categories again brings the full site back.
    Gone with the old site at go-live (decision 71).

60. 18 Nov. Website insights (Vineet, PR #100, migration 0031): Reports has two tabs, Website insights (opens
    first) and Business. The website's tracker (`shared/lib/insights.ts`, `SiteTracker`) sends page views, searches
    (after a typing pause) and 8 buttons (add to enquiry, spec sheet, price sheet, WhatsApp, call, enquiry
    sent, configurator, sample / quote) to `POST /public/insights/events`; table `site_events`; report `GET
    /admin/site-insights` (permission `insights.view`, area `site_insights`, which needs `analytics`). No
    cookie, no IP saved; only known pages (`pages` in `site_insights.ini`, real product and category slugs),
    others saved as "other"; phone numbers and emails in searches hidden; staff and robots not counted.
    Rows deleted after `keep_days` (180) by a job, at start-up and on use, even with the area off. Every
    number in `config/site_insights.ini`. Superset still later (D6): it can read `site_events` as is.
    Backlog section 27, A104-A107.

61. 19 Nov. Home page refresh (Vineet, PRs #103, #107 (= #104), #105, #106, migrations 0032, 0033). Every
    setting in `config/site_ui.ini`, shared in `/public/config` as `site_ui`. The old home page, hero, offer box
    and talk bubbles went at go-live (decision 71); today `enabled = false` only hides the ☀/☾ button and glow.
    i.    Look (#103): white theme, yellow buttons, 3px striped hero line that drives the slides, home cards
          come in from the left, steps light up 1 to 4, sliding partner strip (never empty), glow on Ask Koko
          and WhatsApp, top strip above the dark header. Products page unchanged.
    ii.   Dark mode on every website page (colours only): one sun/moon button, choice remembered, no white
          flash. One colour map in `globals.css` inside `.site-shell` (staff portal never dark); `.keep-light`
          keeps a block light. Light by default (`dark_follows_system = false`).
    iii.  Hero (#107): Admin > Website > Home banner edits slides (text, button, up to 3 pictures) and stat
          numbers (count up from 0); tables `hero_slides`, `hero_stats`; public `GET /public/hero`. No admin
          rows = the built-in hero.
    iv.   Pictures uploaded for the website (file owner `website`) are shrunk with Pillow (approved, 13.0.0):
          longest side `image_max_px`, turned upright, GPS and camera data removed, animations refused.
    v.    Partner logos and pop-up activity (#105): Admin > Website > Partner logos (`brand_partners`, public
          `/public/brand-partners`; `/public/partners` is the partner application form) and Pop-up activity
          (`activity_lines`, public `/public/activity`; real times only, older than `activity_max_age_days`
          hide themselves). Logos sit on a white chip in both themes.
    vi.   The site talks (#106, home page only): one hover bubble (texts `talk.*` in Admin > Text & SEO),
          typing search box, and the "Get your offer" box: pop-ups at `popup_times` from page load, capped
          per visit, one at a time on phones; hovering opens a phone-first form (name, note optional, quick
          T&C, hidden anti-spam field) that closes itself with a warning. Leads come in as source
          `website_offer` (shown "Website offer"), refused when `offer_box` is off.
    vii.  The old "Let's connect" popup stays; the talk layer waits while any popup is open. English only
          for now; the tables can take a language field later.
    Backlog section 28, A108-A111.

62. 23 Nov. Production hosting is a Hostinger VPS. Not the company server, not Oracle
    (R59), not E2E (R69). The platform is deployed at https://twins.kjsindia.com and testing with KJS has
    started. Checked from outside on 23 Nov: http goes to https, `/healthz` 200, `/api/health/ready` says
    ready (database ok, jobs ok), nginx answers directly (no Cloudflare in front), and the live CSP already
    allows the Firebase hosts (R97.i). What is still open on the server: backlog section 29.


63. 26 Nov. Go-live is Tue 1 Dec 2026 (D8; was 11 Dec), Vineet alone. The live server has two nginx: a host
    nginx 1.26.3 does HTTPS and passes requests to our Docker nginx (no Cloudflare in front). Visitor IPs come
    from `X-Forwarded-For`, so the host nginx must set it (R121).

64. 28 Nov. Staff reset before go-live (Vineet, #149): every employee so far is a test account, so all
    employees (never admins) are RETIRED by `python -m app.reset_staff` (check only; `--apply` does it),
    and everyone signs up fresh with the same email. Retire, not delete: about 30 tables point at a person,
    the activity log too (it can't be edited). Retired = Firebase login deleted (first), email
    `removed-<id>@invalid`, disabled, unlinked, logged out, open leads back to unassigned. A `--keep` email
    that matches no employee stops it; a failed person is listed, the rest carry on, exit code 1.
    Run on Mon 30 after the re-test and a backup. Leftovers: backlog R127.

65. 28-30 Nov. Laptop monitoring link (Vineet, #147, #148, migrations 0037, 0038). The monitoring server (repo
    kjs-monitoring-ext) reads attendance from a feed (`/api/v1/integrations/monitoring/api/...`, `X-Api-Key` =
    `MONITORING_FEED_KEY`), and we push to it after every commit that changes attendance or a person (an
    `after_commit` listener; a failed push never fails the punch, the 30 s poll catches up). Its own table
    `attendance_events` (never edited, so a regularization can't fake a past check-in). A forgotten check-out is
    closed by job `monitoring_auto_out` for monitoring only (CRM attendance unchanged). nginx refuses
    `/api/v1/integrations/` from outside; both servers share the Docker network `kjs_mon`. Pages: Admin >
    Employee Monitoring (unlock requests, live status, alerts) and My activity; managers see only people with
    `reporting_to` = them, admins everyone. Alerts reach open tabs at once over a live stream (Server-Sent Events).
    Monitoring is module `monitoring` (needs attendance at least as far). Backlog R129, R131, R132, R133.

66. 30 Nov. Breaks (Vineet, #156-#160, #163, #164, migrations 0039, 0040). Table `breaks`; Break / End break on
    Today; check-out ends a break; a break pauses laptop monitoring (feed events `break_start` / `break_end`);
    reminders to the person at 60 min and the manager at 90. Work hours don't change (guess A112). The switch
    `breaks` in modules.ini is on; off stops starting a break only. Before deploying code older than the breaks
    PRs: `python -m app.rollback_breaks`. Reminders and auto check-out need `KJS__APP__JOBS_ENABLED=true`.

67. 1 Dec. Bell for requests, copies for admins (Vineet, #171, migration 0041). Requests (sign-up, leave, missed
    punch, problem report) ring whoever may decide them, and `notification_service.settle` clears them when
    decided. A new request kind puts its id in the link, so settling one never clears another. Admins get a copy
    of notices about an employee's work (`copy_to_admins`, column `team_copy`), never of chats. Confirmations go
    away after `confirm_seconds`; errors stay. Backlog R134.

68. 30 Nov - 3 Dec. Employee Monitoring screens (Vineet #161, #167-#170, #172; Nishita #194): Team today, One
    employee, Reports, Laptops and alerts; open apps and tabs (admins only, loaded on demand, each look logged:
    guess A113); screenshots per monitor; One employee's timeline in pages of `timeline_page_size`
    (`monitoring_link.ini`, default 10), screenshots above it, the day bar shows only Productive, Unproductive
    and Break. Backlog R132.

69. 2-3 Dec. The frontend is organised by feature (Vineet, #173-#179, move-only). Layers one way:
    `app` → `shells` → `features` → `shared`. Each `features/<name>/` has an `index.ts` (its front door); other
    code imports a feature through it. `frontend/tests/boundaries.test.mjs` (in `npm test`) checks the rules;
    they are written in `frontend/CLAUDE.md` item 6. `"sideEffects": ["*.css"]` in package.json keeps page sizes
    the same. Backlog R136.

70. 3 Dec. Category groups come from `config/catalogue.ini` (Vineet, #180): `[catalogue.groups]` says which
    categories sit inside another (`confectionery = chocolate-bars, wafers, ...`). A new group (tea) needs no
    code. `/public/categories` sends each category's `parent`. The file is strict: a bad file is refused and
    the last good groups kept.

71. 3 Dec. The new website (Vineet, #181-#190, #192, #195; migrations 0042, 0043). One look: colours and fonts
    in `shells/site/tokens.css` (a restyle = new values there), parts in `shared/ui/site/`, every style scoped to
    `.site-new`. Admin > Website builder (permission `website.layout`, module `website_builder`): each page's
    sections in order, on / off, and client packs (`site_sections`, `client_packs`); the site draws pages with
    `PageBlocks` and always falls back to a default, never a blank page. Products have pack kinds, blends and
    bulk sizes (lists, `catalogue.ini` limits). Private label has a 3D label demo (three.js 0.187.0 pinned,
    loaded only on that page and only with WebGL2). The old site went at go-live (#192): hero slides, search,
    configurator, offers ticker, offer box, top strip, talk bubbles, Connect pop-up and their settings. The
    `hero_slides` and `offers` tables stay until a backup-first clean-up (R138). Footer LinkedIn:
    https://www.linkedin.com/company/kjs-india-pvt-ltd/. Backlog R137, R138.

72. 3 Dec. Real roles with a super admin (Vineet, #191, #193, migration 0044). Table `roles`; 5 starting roles:
    Super admin, Admin, HR, Manager, Staff. tech@kjsindia.com is Super admin (the migration stops if it is
    missing or not active). A person's access = their role's permissions + their own extras
    (`effective_permissions`). The server enforces: you only change people below you (their permissions a
    strict subset of yours; `leads.view` not counted); nobody gives what they don't have; `roles.manage` only
    with the locked Super admin role, which always has every permission; the last super admin can't go; a
    stale save is refused. Giving a role equal to your own needs the tick `roles.give_equal` (the Admin role
    has it). `users.role` stays and follows the role ("admin" = full access), so old checks keep working; the
    frontend uses `can(me, ...)` and `fullAccess(me)`. Screens: Settings > Roles, the role picker on a
    person's page. Rollback: revert the release; `users.role` is still there. Backlog R139.

73. 4 Dec. Auto Mailing inside the portal (Nishita, #200; translate fixes #37 on kjs-global-site, 10 Dec). Staff
    send bulk emails (catalogues, offers) from their own @kjsindia.com Gmail, so replies come back to them. The
    backend and database are a separate app (repo Nishita-Shirvi/kjs_mailing), live on the same VPS as its own
    Docker stack `kjs-mail` (code /srv/kjs-mail/app, port 8100, own Postgres). Only the screens are in the
    portal: `features/mailing/` (a copy of the mailing app's screens, styles scoped under one root class, own
    calls to `/api/mail/*`, own cookie `kjs_mail_session`, own Google sign-in; it uses none of the portal's api,
    login or Firebase), page /employee/mailing, an "Auto Mailing" button on Today. `/api/mail/*` goes to the mail
    backend: the host nginx on the server (`location /api/mail/` in `deploy/host-nginx/conf.d/kjs.conf`), and
    `next.config.mjs` (`MAIL_API_URL`, default http://127.0.0.1:8100) on a PC. Nothing is shared (tables, ports,
    cookies, class names, routes). Fixes to the screens are made in auto_mailing first and copied over.
    Backlog R141.

74. 7 Dec. People & Hierarchy, the "Employees" window (Nishita, #209-#217; switched on in #218). Opened from the
    attendance page's bottom bar; tabs All employees, Employee tree, Department tree, Absent today, Upcoming
    birthdays, Manage. `people.view` opens it; `people.manage` opens it too and adds Manage (place new joiners,
    move people, tick "Can open Employees", remove, restore). Remove also needs `staff.approve` (the account is
    switched off and their team moves up); only an admin restores. "Placed": the top is an admin with no
    manager; everyone else must reach the top through active, placed managers and have a department from
    `config/people.ini` (departments, birthday_days, birthday_soon_days, name_max); the rest are "Waiting to be
    placed". Birthdays use the IST date. Module `people` (needs attendance). Example tree on a PC:
    `python -m app.seed_people_demo` (18 people; `--remove` takes them out; refuses on production or when the
    MONITORING settings are set). Backlog R142. Also a page of its own: Employees > Team (`/admin/people`).

75. 9 Dec. Password boxes have an eye button (Nishita, #16 on kjs-global-site): staff login and Profile > Change
    password. `shared/ui/PasswordInput.tsx` + `shared/lib/password-toggle.ts`; the eye is `type="button"` so it
    never submits. Left out on purpose: the mailing PIN box and the admin "Add user" one-time password.

76. 10 Dec. ESLint for the frontend (Nishita, #36 on kjs-global-site): `eslint` 9 + `eslint-config-next` 16 (dev
    only), `frontend/eslint.config.mjs`, `npm run lint`, a lint step in CI. 0 errors; `react-hooks/set-state-in-effect`
    and `react-hooks/refs` are "warn" until their count reaches 0, then back to "error". Build folders `.next-*/`
    are skipped. `useNow()` (`shared/lib/now.ts`) is the one way to show a ticking clock. Backlog R143.

77. 4 Dec. The Lead Harvester is gone (Vineet, #197 on kjs_m, migration 0045). It is being built as a separate
    system; later this platform will only receive its leads through an API (backlog R146). Removed: the Client
    Schedulers page, the harvest API, model, services and job, `config/harvest.ini`, the `lead_harvester` area,
    `HARVEST_*` settings. 0045 drops `harvest_runs` and `harvest_sources` with no backup (decided); buyer records
    it added are kept. A leftover `lead_harvester` line in modules.ini, harvest.ini or `KJS__HARVEST__*` is
    ignored with a start-up warning. For the API later: the duplicate check, the DPDP filter
    (`harvest_filter.py`) and the SSRF guard (`harvest_net.py`) are in git history (before 6ca88ff).

78. 4 Dec. Chat is on for everyone (Vineet, #199 on kjs_m): `chat = on` in `config/modules.ini`.

79. 10 Dec. The staff portal's new look (Vineet, #24-#34 on kjs-global-site; switched on in #38). Navy + gold,
    Plus Jakarta Sans headings; the website is not touched. Replaces decision 23.
    i.    Switch: `[portal] new_look` in `config/portal.ini` (true since #38), sent in `/auth/me`; PortalShell then
          adds the class `portal-new`. Off = exactly the old look. To switch it off without a PR: on the server
          add `KJS__PORTAL__NEW_LOOK=false` to `deploy/.env` and run
          `docker compose -f docker-compose.prod.yml up -d backend` (or edit portal.ini there: applies in 3 s,
          but then `git pull --ff-only` stops if a later PR changes that file).
    ii.   How: the old Tailwind colour names read CSS variables whose fallbacks are the old colours; the new
          values are set only under `body:has(.portal-new)` (`shared/ui/tokens.css`). New-only styles use the
          `newlook:` variant, or `:where(body:has(.portal-new))` rules in `globals.css`'s components layer (the
          `:where` keeps them weak, so a page's own classes still win).
    iii.  Kit in `shared/ui/ui.tsx`: Button (`buttonClass`), Chip, Card, Switch, Tabs, Segmented, PageTitle,
          EmptyState; StatTile with a sparkline; DataTable turns into cards on a phone (new look only).
    iv.   New with it (Phase 4): Ctrl K / ⌘K "Find a page" (`shells/portal/QuickFind.tsx`); "Needs you" and
          "Recent activity" on the computer dashboard; Leads summary numbers and reply-timer rings (the server
          sends `timer_used` in working minutes, from `reopened_at` for a reopened lead); the dashboard counts
          enquiries "from N people" (`leads_people`; the old "14 enquiries vs 5 leads" was wording, not a bug);
          permission codes, config keys and audit JSON shown in plain words (`shared/lib/plain-words.ts`); the
          browser tab shows the page name.
    v.    Not finished: backlog R144 (13 pages only recoloured, sidebar logo, check by eye).

80. 10 Dec. Manage employees: a name opens that person's day in Employee Monitoring (Vineet, #39), like the
    dashboard's Staff list, but with no × (no `?from=`). Both pages use one rule, `mayOpenDay` in
    `shared/lib/can.ts` (monitoring on, `monitoring.view`, full access or the person reports to you; not a
    pending or rejected sign-up). Otherwise an admin's click still opens Edit. The tab is in the address
    (`?tab=disabled`); the search is given back once after Back from a name (sessionStorage, same person only).
    Rule for any page: change the address with `window.history.replaceState(null, '', url)`, never with
    `window.history.state` as the first argument (Next 16 then skips its router, which later writes the old
    address back). kb: "replaceState in Next 16".

81. 11 Dec (assignees and the list changed by decision 98, timers and statuses by 109). Tasks & Track became a ticketing tool (Nishita, #46-#48, #50, #52, #53, #56, #57, #59 on
    kjs-global-site; migrations 0048, 0048a). Spec: the prototype artifact. Module `tickets` in modules.ini, limits
    in `config/tickets.ini`. Backlog R147-R148.
    i.    Everyone sees every ticket; anyone raises, takes, changes status, comments, adds files and links. Every
          change asks "Why?" (Activity + audit). Only the super admin (`tickets.manage`) edits the settings and
          deletes tickets (soft).
    ii.   Settings live in the database (one `ticket_settings` row, `version` for "someone saved meanwhile"),
          changed on Settings › Ticket settings with no deploy: renamed words, statuses (Finished), severities
          (SLA hours, P1), types, projects + sub projects, prefix, hidden tabs, auto-assign, P1 people, Report a
          problem values and people. A value tickets use can't be removed or change Finished (409, lists which).
          Saved names pass unchanged even if a limit in tickets.ini is lowered later.
    iii.  SLA counts every hour. The resolution clock starts at `sla_from` (raise, reopen, or a stricter severity,
          but a more urgent ticket never gets more time). The list ("breached") and the job use the same deadline.
    iv.   Job `ticket_watch` (needs the jobs switched on, PR #45): auto-assign after N minutes unassigned to the
          person with the fewest open tickets (not someone taken off it, not the raiser unless alone, only
          `is_available`; nights/Sundays/holidays only P1); escalation once per deadline to assignees + their
          managers (else the raiser's manager, else admins). P1 alert: every admin + the picked people, once per
          incident.
    v.    Report a problem raises a ticket (tickets on), screenshot on the ticket; bells/emails of report tickets
          never carry the title or text. Settings that can't make a ticket → saved as a complaint (never lost).
          Complaints is out of the menu; the page still works at /admin/complaints.
    vi.   Old tasks are not shown anywhere (agreed): a lead's Task tab raises a ticket (only the lead number in
          it); Today's tiles count tickets.
    vii.  Locks are always taken in the same order (two deadlocks found by race tests: take vs change; linking a
          pair).

82. 10 Dec. Excel / CSV preview is read in the browser with `read-excel-file` (pinned 9.3.25); SheetJS (`xlsx`)
    removed (Vineet, #43). Why: the VPS can't reach cdn.sheetjs.com, so the deploy hung at `npm ci`; `xlsx` was
    our only package from outside npm. Reading on the server with openpyxl (#42) was closed: three review rounds
    each found a crafted file past its memory caps. In the browser a bad file only slows the viewer's own tab.
    exceljs was turned down (unmaintained since Oct 2023, 169 packages, 8 audit findings; read-excel-file has 7, 0).
    i.    `read-excel-file/universal-single-thread` (no workers: our CSP blocks blob: workers). Numbers come as the
          exact text in the file, so IDs keep every digit.
    ii.   `shared/lib/preview.ts`: cell text (dates read as UTC: 20-Nov-2026, 20-Nov-2026 14:30, 09:05 for a time
          alone; TRUE/FALSE; float noise to 15 digits; 1904 files), limits (1000 rows, 50 columns, 20 sheets,
          cut), a small CSV reader (quotes incl. line breaks, `,` `;` tab, UTF-8 BOM / UTF-16 else windows-1252).
    iii.  Not like Excel: % and fixed decimals (12.5% shows 0.125), formula errors (#N/A) show empty; a note under
          the table says so. Old .xls: Download only. Hidden sheets show. Backlog R149-R151.

83. 10 Dec. Manage employees: a plain click on a link to the page you are on (sidebar "Employees", the "People"
    tab) clears its search (Vineet, #44). Next.js keeps the page open and only changes the address, so the
    search stayed. `isLinkToPage` in `shared/lib/address.ts` (same path on this site, this tab, no Ctrl / Cmd /
    Shift / Alt, not _blank or download). Back from a name still gives the search back. Ctrl K to the same page
    keeps it (R152).

84. 11-12 Dec. Background jobs are back on, with fixes (Vineet, #45, #49; migration 0049). `jobs_enabled = true`,
    batches and order_boards `on` (decision 46 had them off).
    i.    Take-back: a record with no result after `assign.ini take_back_days` (3) working days goes back to the
          pool (inside the auto-assign run, same lock); a bell the working day before. A note alone never keeps
          it: the clock counts from the last save, and the note moves into its notes. Undo (done -> to do)
          restarts the clock. A batch with nothing left becomes "returned" and no longer counts towards
          max_batches_per_day.
    ii.   Taken-back records wait behind fresh ones and never go back to the person they came from
          (`returned_at`, `returned_from`).
    iii.  Approving leave no longer switches "receiving tasks" off. sla_check (gone, decision 91) and board_alerts don't bell disabled
          people. purge_deleted_files tries the oldest first; monitoring_events_purge does 5,000 a run.
    iv.   The ini lock is re-entrant (`RLock`): a log line written while the config loads made the app hang
          (it hung CI on #45 and #64).

85. 11 Dec. Settings › Background jobs (Vineet, #51, #55, #58; migrations 0050, 0051). Permission `jobs.manage`
    (protected, decision 86). Per job: on/off (`job_settings`, no row = on), Run now, how the last run went.
    i.    Job settings can be changed in BOTH the ini files and the portal (Vineet, 11 Dec). Order: default < ini
          file < portal (`config_overrides`) < `KJS__` env. This changes decision 56 for these keys only: sla x3 (gone, decision 91),
          assign batch_size / max_batches_per_day / work_start / work_end / take_back_days, notifications
          email_attempts / stuck_retry_minutes / admin_copy_days, breaks x2, monitoring_link auto-out x3 /
          keep_events_days / alerts_catchup_hours, site_insights keep_days / cleanup_every_hours. Same checks as
          the file; a key the env sets is refused (409). Reset goes back to the file's value.
    ii.   Portal values are read at start, every 10 s and right after a save. After a restart, jobs wait up to
          120 s for them; deletes by keep days wait until they are read. Command-line scripts read only the files
          (R155).

86. 11 Dec. Protected permissions (Vineet, #61; migration 0052). New: `leads.assign`, `leads.download`,
    `permissions.give_protected` (none in ADMIN_BASE). The protected list starts with jobs.manage, leads.assign,
    leads.download; `permissions.give_protected` and `roles.manage` are always on it.
    i.    A protected permission is given or removed only by the super admin, or a trusted admin who has it too
          (`role_service.can_give_key`). `permissions.give_protected`: the super admin only.
    ii.   A trusted admin is a role the super admin makes (e.g. "Main admin" = Admin + give_protected + the
          protected ones). The staff screens grey out (🔒) what you can't give; Settings › Protected permissions
          is the super admin's list.

87. 11-12 Dec. Outcomes for records and leads (Vineet, #63, #65, #66; migrations 0053-0055).
    i.    One outcome list on the server (`app/core/outcomes.py`: worked / waste, GET /employee/outcomes). Leads
          still accept any text when closed (old values kept).
    ii.   Imported records get a `result`; the free text stays as the note. Import skips a row whose email or
          phone is already a lead ("already in the system"; spam / wrong number leads don't count). "No reply"
          sends a record to someone else, up to `assign.ini no_reply_tries`.
    iii.  Call back needs a day (tomorrow .. `call_back_max_days`, 30), working days only. A bell on the day; no
          result take_back_days working days after it: back to the pool. A note doesn't restart that clock, only a
          new day does.
    iv.   Make a lead: a worked record with a phone becomes an internal lead of its holder (`lead_id`); refused
          (409 lead_exists) if the buyer is already an open lead (same email or phone).
    v.    Excel of records (assign.manage + leads.download): streamed, every cell text (formula-like text wrapped),
          up to `export_max_rows` (20000), audit row "records.exported".

88. 12 Dec. Every batch is a ticket (Vineet, #69; migration 0056). The auto-assign run raises a work ticket per
    batch (source "batch", Low severity, first project, type Task) for the person, with no customer details;
    `batches.ticket_id`. It closes when the batch ends (all worked, taken back, person left). Ticket code now takes
    user None for the job (created_by NULL). Low stays as is (Vineet, 12 Dec): SLA is per severity, not per
    ticket. Work tickets still escalate at 45 h (R160).

89. 12 Dec. Leads › All leads (Vineet, #71-#73; migration 0057). Page /admin/leads-hub (`leads.assign`). Since 13 Dec:
    /employee/leads, one row per buyer (decision 90).
    i.    One list of leads and imported records (records only if you can see Auto-assign), with filters.
    ii.   Give: ticked rows or Latest / Oldest N, to people with a number each (or turn by turn). Only unused rows
          are given; rows someone already holds are skipped and counted (Vineet: option 1). Refused: inactive, on
          leave, no leads.view. Asks before giving. One ticket per person (source "assignment",
          `assignment_items`).
    iii.  An enquiry given here and still "new" after take_back_days working days is unassigned again (job
          `leads_take_back`, same rule as records; bell the day before).
    iv.   Download: `leads.assign` + `leads.download`, streamed text cells, `leads.ini download_max_rows`, audit
          row. No PIN yet (Vineet, 12 Dec: later).
    v.    Auto-assign Preview can change THIS run only (untick, add someone, categories, size); nothing is saved;
          the audit row says one_run.

90. 13 Dec. One Leads page, one row per buyer (Vineet, #77-#79, #82; migration 0058). Changes decision 89.
    i.    The menu's Leads link opens /employee/leads. Website / Koko / Internal are a filter (chips); the All
          Enquiries tab and the lead tabs are gone. Old pages (/employee/contacts, koko-leads, internal-leads,
          /admin/leads, /admin/leads-hub) redirect there.
    ii.   Same buyer = same phone (6+ digits, not a placeholder like 0000000000 or 1234567890) OR same email, also
          through a third enquiry (the old Contacts rule). `leads.person_id` = the buyer's smallest lead id;
          `lead_person_service` links them (advisory lock per phone / email key).
    iii.  Giving a buyer gives all their open enquiries to one person (one ticket). A buyer already with someone:
          their new enquiries (website, Koko, typed-in, imported) go straight to that person, with a bell and
          on their ticket. A closed enquiry stays as history. Imported records that match an enquiry are not
          listed again (the Excel keeps them).
    iv.   Move moves the whole buyer. Take-back works per buyer, never while one enquiry is answered; the
          take-back job also joins buyers split between a colleague and the free list.
    v.    Staff read the list with leads.view: their own and unassigned buyers, no records. leads.assign or
          leads.view_all see every buyer and the records. Give, people and Excel stay leads.assign
          (+ leads.download).
    vi.   Choices made without asking (can be changed): a holder on leave is still the holder; a switched-off
          holder is no holder; with two holders (old data) the newest open enquiry counts; an owner's handover
          moves only what they hold, an admin's Move moves all open enquiries. The creator of a typed-in lead may
          add its files for `leads.ini creator_file_minutes` (30).
    vii.  The lead page shows its tickets (Ticket card, Tickets tab), "Move to…", no timer pill, no Proposals.

91. 13 Dec. No lead response timers (Vineet, #81 in #82). Deadlines run on tickets (Ticket SLA, unchanged).
    i.    Gone: job `sla_check`, `config/sla.ini`, GET /admin/sla, the timer fields on a lead, overdue / late
          leads on the overview, Team today, One employee, Alerts and the Business report, the timer ring and SLA
          filter on My day, GET /admin/leads, GET /employee/contacts (list), leads.ini admin_page_size and
          due_soon_minutes.
    ii.   Stays: responded_at / resolved_at (timeline), open lead counts, the contact page, the assign route,
          old `lead.sla_breach` bells (history). No migration (`escalation_level` stays, unused).
    iii.  Old data is safe: an old sla_check job row, old `sla.*` portal overrides, leftover leads.ini lines and
          an old ?sla= link are ignored. Server: remove any `KJS__SLA__*` line from `.env`.

92. 14 Dec. Activity log in pages (Kunal, #124; from Kunal's ticket #11). No migration.
    i.    `config/audit.ini page_size` (10, allowed 5 to 100). GET /admin/audit/page?page=N gives
          {rows, total, page, page_size} (audit.view + audit area; `audit_service.page`). The old GET /admin/audit
          stays for the dashboard's Recent activity card.
    ii.   Page numbers: first, last, current ±1, "…" for gaps, Previous / Next. A Details cell shows 2 lines;
          "Read more" / "Show less" only when it is longer (measured, so it follows the window width).
    iii.  Code in `features/audit/`; the app page is thin.

93. 14 Dec. Chat upgrade (Kunal, #127-#130; migrations 0062, 0063). Four stacked PRs, agreed 14 Dec.
    i.    Sidebar (#127): search box (chats, and colleagues without a DM: "Start a chat"); each chat shows its last
          message (cut to `chat.ini preview_chars`, 80), time and "You:" / first name. Profile icons = initials on
          a colour per person (`Avatar.tsx` is the one place to add photos later).
    ii.   Status dots (#127): online = chat page open (a chat_hub connection), break = open break on TODAY's
          attendance, offline = neither; break beats online. Only for people who share a chat with you
          (GET /chat/presence). Live `presence` event when the first tab opens / last closes and from the break and
          check-out routes; the page also asks again every `presence_refresh_seconds` (60).
    iii.  Reactions and typing (#128, migration 0062 `chat_reactions`): any member; emoji only (max 16 chars), up
          to `reaction_kinds_max` kinds per message, `reactions_per_minute` per person; deleted message or
          archived chat = 409. Typing goes over the WebSocket at most once per `typing_send_seconds`, shown
          `typing_show_seconds`; hard stop MAX_TYPING_FRAMES = 60 per 30 s in `chat_hub.py` (security, not ini).
    iv.   Files and emoji picker (#129, migration 0063 `chat_messages.file_ids`): an upload is a private draft
          (owner `chat_draft`, only me); sending moves it to owner `chat` (members read it, others 404, nobody
          asks to delete it). At most `files_per_message` (10); text may be empty. Pictures shrunk, EXIF / GPS
          removed. Deleting the message moves its files back to the sender's drafts. Emoji: our own list
          (`emoji.ts`, about 260, no package). GIFs only as uploaded files: no GIF search (by choice).
    v.    Profile panel (#130): click a person's icon or name; GET /chat/people/{id} (`services/chat_people.py`),
          any logged-in staff: name, job title, department, manager, email, phone, employee code, photo. Phone
          and email for every colleague: decided by Kunal 14 Dec. Nothing else (no birthday, role, attendance).
          Disabled / waiting / unknown = 404. Photos elsewhere: decision 118.
    vi.   `chat_service.py` and `ini_models.py` are off the file-size allow-list: new code went to
          `services/chat_sidebar.py`, `chat_reactions.py`, `chat_files.py`, `chat_messages.py`, `chat_people.py`
          and `core/config/ini_chat.py`.

94. 15 Dec. Mention alert (Vineet, #132). No migration.
    i.    A new chat.mention / ticket.mention: a short chime (Web Audio, no file), the bell shakes every
          `notifications.ini bell_shake_seconds` (15) until opened, and the tab title blinks while hidden.
          Not for a chat you muted (the list marks those `quiet`; they still show in the bell).
    ii.   A hidden tab checks every `hidden_check_seconds` (60, 0 = off) and stops after a 401. Its answers reach
          only the mention watcher (`updates.ts` subscribeAny): background pages never reload.
    iii.  The chime plays once per browser, in a tab that can play sound (browsers need one click on the page
          first); `mention_sound` switches it off. Taskbar flash, Windows pop-up and a mute switch: dropped.

95. 15 Dec. Reminders and daily summary (Vineet, #133-#134; migration 0064 `sent_once`).
    i.    Not punched in: shift start + 30 min. Still punched in: shift end + 15 min. Ticket due: 60 min before its
          resolve deadline, to its assignees (not on hold). Settings in `config/reminders.ini`.
    ii.   Punches are matched by punch TIME (from `early_minutes`, 180, before the shift), not by the attendance day
          they are filed under: night shifts after midnight, overtime after the shift and an open punch-in younger
          than `attendance.ini max_shift_hours` all count right.
    iii.  Only people who punched in the last 30 days and can see Attendance; working days, not on leave.
    iv.   Daily summary 09:30 and 18:30 (bell only, no email: `notify(..., email=False)`); admins also get who is
          on leave / didn't punch in and waiting leave requests. "Late" only for tickets with a deadline, not on hold.
    v.    Every reminder and summary goes once (`sent_once`, unique person + key). Each person is handled in its
          own savepoint: one failure is logged and never stops the others.

96. 15 Dec. KJS Bot (Vineet, #136-#138; migration 0065). Agreed 14 Dec.
    i.    Every new notification is also posted in the person's own "KJS Bot" chat (chat kind `bot`, one member,
          messages with no sender), so it can be read again after the bell is cleared. Not copied: chat mentions
          (already in their chat), monitoring alerts, admins' Team activity copies, ones older than 24 h when first
          seen (only new notifications: existing ones were marked at migration). Kept 30 days (was 90).
    ii.   Switch `modules.ini bot` (does nothing while chat is hidden; never needs changing to switch chat off).
          Settings `config/bot.ini`.
    iii.  Links are checked for the reader (as the bell does), for the list and for live messages alike.
    iv.   Approve / Reject under leave, missed-punch and file-delete requests: the same APIs as the Approvals page.
          A decision anywhere marks every bot copy "Approved by X". Approving a file delete asks first.
    v.    Commands (no AI; plain sentences: decision 107): /help, /today, /leaves (taken this year, not the balance), /tickets,
          /leads, /hours. Same data and permissions as the pages.

97. 15 Dec. Office TV screen (Vineet, #156-#163; migrations 0066-0069). A TV on the wall opens `/screen`.
    i.    Three pages in turn: Today, Sales, Support, plus the "Working on now" panel and pop-ups (PC locked, P1
          ticket, website or portal down). Counts and ticket numbers; a ticket title only if the super admin allows it.
    ii.   A TV is not a user. It shows a 6-character code (10 minutes); the super admin types it in Reports & settings
          › Manage dashboard (`/admin/screen`). The TV's key opens only the screen's own data; Switch off works at once.
    iii.  Permission `screen.manage`: the super admin only, never a personal extra. Area `screen` in modules.ini
          (`admin` for now). What is shown is set on the page (`screen_settings`); how it runs is in `config/screen.ini`.
          Code life and wrong-code limits stay in code (security).
    iv.   People: everyone shows until hidden (`screen_people`); a hidden person is never sent or named.
    v.    Job `screen_site_check`: down after `site_down_after` (2) failed checks in a row; one pop-up per event.

98. 17 Dec. Tasks & Track list, one assignee per ticket (Vineet, #173-#175; migration 0072). Changes decision 81.
    i.    List: Severity, Type, Project and Assignee drop-downs and an Escalated on/off button. Columns: Ticket, Title,
          Status, Severity, Project, Assignee, Response SLA, Resolution SLA. 20 a page (in `tickets.ts`, not config),
          newest first; Ticket and both SLA headers sort (Response SLA: answered ones last). Phones: cards; status tabs and drop-downs scroll.
    ii.   A ticket has one assignee (`tickets.assignee_id`) or none. Everyone else linked is a member (table
          `ticket_assignees`; the assignee is a member too). At the switch-over the first active person assigned became
          the assignee. Report a problem: members only. Board step: the head is the assignee.
    iii.  Assignee only: Mine, the Assignee filter, auto-assign, bot, daily summary, TV. Assignee + members: comment and
          status bells. Due reminders and late alerts: the assignee, else the active members.
    iv.   Auto-assign skips a ticket that never had an assignee but has active members (Report a problem). One someone
          unassigned is still handed out (they stay a member). A head-only change on a step doesn't move its open tickets.

99. 22 Dec. Add a lead: no field is a must (Vineet, #181). No migration.
    i.    A lead staff type in or import needs any 2 of its 9 fields (`leads.ini min_fields`); files and Extra Info don't
          count. A typed phone or email must still be valid. Website, Koko and partner forms are unchanged; "Make a
          lead" from a record still needs a phone.
    ii.   No name: screens, bells, tickets and the bot use `Lead.display_name` (company, "Phone ending 3210", email,
          "No name"). The Excel keeps the name as typed (empty).

100. 22 Dec. The Permissions box shows what the role gives (Vineet, #180). No migration.
    i.    Employees › edit › Permissions: the role's permissions are ticked and greyed ("from their role"); to remove
          one, change the role. Saving still sends the person's extras only. An extra the role also gives stays removable.

101. 22 Dec. Half days, menu by permission, team report on screen (Vineet, #185-#188, #204; migration 0073).
    i.    Half-day leave: the person picks first or second half. It counts 0.5 leave + 0.5 present, or 0.5 absent if they
          never came. One rule for all pages and the Excel: `services/attendance/half_days.py`.
    ii.   My batches needs `leads.view`, and auto-assign skips anyone without it. My order boards shows to people on a
          board, owners of one, and `boards.manage`. By permission, never by role name.
    iii.  Team attendance › View report: on screen first (`attendance.manage`). The Excel needs the new
          `attendance.download` (0073 gave it to everyone who had `attendance.manage`); it covers the leave Excel too, and
          the monitoring Excel leaves attendance out without it.
    iv.   A holiday that is removed puts approved leave (or the half day) of that day back; a punched day is never
          touched. Working on a holiday is a normal worked day, also with an approved half day.

102. 22 Dec. Leave Management System (Vineet, #189-#195, #199, #200, #205; migrations 0074-0078).
    i.    Two approvals: the manager (`users.reporting_to`, no permission needed), then HR (`leave.approve_hr`). No active
          manager = straight to HR. One person who is both decides once. Whoever HR gave the manager step to can't do the
          HR step too (the real manager and admins may). Admins may decide their own leave for now. A rejection needs a
          reason.
    ii.   Tables: `leave_types`, `leave_policies` (versions with a start date), `leave_ledger` (rows are only ever added;
          the balance is their sum), `leave_balance_locks`, `leave_settings`, `leave_approvals`, `leave_days`.
    iii.  Asking reserves the days, HR's yes takes them, a no or a cancel gives them back. Too few days never stop a
          request: HR splits the rest into unpaid and advance. An advance takes the balance below 0; the next credits
          fill it, and days about to end pay it first.
    iv.   Permissions: `leave.approve_hr`, `leave.manage` (types, policies, go-live, runs), `leave.adjust` (days by hand).
    v.    Switch `leave` in modules.ini (needs `attendance`): `off` = no balances, asking and approving still work;
          `admin` = HR's page works, staff see no balance; `on` = all (now). Staff see balances only from the go-live
          date HR picks. Limits: `config/leave.ini`; the number of days is never in config, HR sets it in the policies.
    vi.   Job `leave_credits` gives, carries and ends days. Each credit has its own key, so running twice gives nothing
          twice. Switched off, or moved out of a department that has the type: the days earned until then stay, none for
          the time away. Moving in gives nothing for the months before.
    vii.  Policies: by period, or X days for every N calendar days (not days worked). At the year's end: carry, encash,
          end, or a mix, each with a limit. A credit keeps the rule it was given under. Encashment is a record only.
    viii. Leave cancelled after its year closed meets the carry limit then. Leave asked for before go-live never touches a
          balance. Leave asked for in a new leave year before its days are given counts as short. No probation.
    ix.   Documents and reasons may be medical: only the employee, who decides, and HR see them. Never in bells, the bot,
          the activity log or reports.

103. 22 Dec. My activity shows my breaks (Vineet, #206). No migration.
    i.    An "On break" figure and the day's breaks, from `GET /attendance/breaks`: always my own, and the same total as
          the Attendance page. Days with breaks still show them when `breaks` is switched off.
    ii.   A night shift's break after midnight is listed under the check-in day; the page says so.

104. 22 Dec. Dependabot skips version updates of httpx and fastapi (Vineet, #196); security ones still come. fastapi 0.168
    hides the routes from the route tests (they now fail if they find too few); httpx 0.29 clashes with firebase-admin.

105. 23 Dec. Error alerts by email (Vineet, #213, #214). Sentry was tried and dropped the same day: our own logs and email do
     it, with no new package or service.
    i.    The backend logs an error: everyone holding `jobs.manage` gets one email and a bell within a few minutes. An alert
          names every error, never its own text (it can hold personal data). A broken config file at startup is told too.
    ii.   `core/error_watch.py` counts error lines in memory (same event, type and place = one group); the job `error_alerts`
          sends them. Told again after `notifications.ini error_repeat_minutes` (60). Off: Settings > Background jobs.
    iii.  Not covered: the server, database or mail server down (backlog R82), and crashes in a visitor's browser (R81).

106. 23 Dec. Portal menu: pinned or auto-hide (Vineet, #215).
    i.    Computer: a pin keeps the menu open, remembered in this browser (`kjs_menu_pinned`). Not pinned (the start for
          everyone): hidden, slides out when the mouse reaches the left edge. Phones and touch: the menu button only.
    ii.   Rules in `shells/portal/menu-peek.ts`, opening and closing in `useMenu.ts`. Reset order has an Undo for 8 seconds.

107. 23-24 Dec. KJS Bot does the work (Vineet, #216-#226; migrations 0081-0083). The person asks in plain words; the bot looks
     things up or prepares the change.
    i.    Where: the round button at the bottom right of every portal page, and the KJS Bot chat. Both are the same chat.
    ii.   No access of its own: each action checks the person's own permissions and uses the same service as the page.
    iii.  Every change is a card and only **Confirm** saves it, once. A card works for `card_minutes` (30). If the ticket or
          lead changed meanwhile, nothing is saved. "Show me" opens the real New ticket form and fills it; the person presses
          Raise ticket.
    iv.   It can: raise, change and comment on a ticket; ask for or cancel leave; a note, contact, outcome or hand-over on a
          lead; ask to fix a punch; approve or reject what waits for this person (leave, punches, long meetings); add a
          holiday; answer questions about work, leave and tickets.
    v.    Never, only a link to the page: roles, permissions, passwords, staff accounts, deletes, ticket settings, monitoring,
          new leads (phone and email must not go to the AI), boards, imports, leave rules. `tests/test_bot_covers.py` lists
          every route that changes something: a new route in neither list fails the test.
    vi.   AI: Groq with its own key, `STAFF_BOT_KEY` and `STAFF_BOT_MODEL` in `.env`. No key = AI off, never Koko's key.
          Switch `modules.ini bot_ai` (`on` for everyone since 24 Dec, #228), limits in `bot.ini` (`ai_...`).
    vii.  Sent to the AI: the question, the last few questions and its replies, the person's own notes, lists of projects, ticket
          and leave types. Not sent: answers from our data, phone, email, leave reasons.
    viii. Passwords, PINs, OTPs, PAN, Aadhaar and card numbers: the AI gets them the first time (it has to read the question).
          After that it sees a label like [hidden-3fa9c1], and the person's own text goes back into the card
          (`services/bot_secrets.py`). They are refused as notes.
    ix.   Super admin > Manage KJS Bot (`/admin/bot`, permission `bot.manage`): pause, extra instructions, daily limits, usage
          (totals only, never what was asked). The safety rules are in code and come after the instructions, on purpose: put
          before them, a note could beat them.
    x.    Memory: do it / show me (`/preference`) and up to 15 notes (`/memory`, `/forget`). Only the person sees them. Chats
          are deleted after 30 days, with what the person typed; notes stay.
    xi.   A new change = one entry in `services/bot_changes.py`: `prepare` saves nothing, `save` calls the page's service. A
          form with "Show me" = its steps (like `features/tickets/guideSteps.ts`), `guided=True`, one line in `GUIDES`
          (`BotCard.tsx`).

108. 13 Dec. Portal light / dark theme (Nishita, #83; migration 0059).
    i.    A Light / Dark switch on the Profile page. Saved on the account (`users.theme`), so it follows the person to every
          device; everyone starts on light. Switch: `portal.ini theme_toggle`.
    ii.   One colour map, no `dark:` classes: night values in `shared/ui/tokens.css`, old fixed classes mapped in
          `app/globals.css`. Class `portal-dark`, browser key `kjs-portal-theme`: never mixed with the website's dark mode.
    iii.  A new light background class needs a dark rule, or `frontend/tests/portal-dark.test.mjs` fails.

109. 13-26 Dec. Tickets: new panel, no New status, what stops the timers (Nishita, #84, #86, #125, #126, #146, #154, #232;
     migrations 0060, 0061, 0070). Changes decision 81; the list itself is decision 98.
    i.    The New status is gone (0060): tickets start Open. Old history rows keep "New".
    ii.   The panel slides in from the right over the whole screen; its width is dragged and kept in this browser (limits in
          `tickets.ini panel_width...`).
    iii.  A status can have "Pauses SLA" (On hold, Waiting for reply): the resolution clock stops and the time is given back
          (`tickets.sla_paused_at`). Never the first status or a finished one; can't change while tickets use it. Late before
          the hold stays late. No time back for holds before 0061.
    iv.   While on hold, Response shows "Met on time", even if it was late; the real result is back after the hold. Display only.
    v.    A reply is any status change (the raiser's too) or a comment by someone other than the raiser. Assigning and changing
          severity, type or project never count.
    vi.   Closed tickets always come after open ones, whatever the sort.
    vii.  The Comments badge counts other people's comments since I last opened the tab (`ticket_comment_reads`). Comments
          older than the release, or than the person's account, are not new.
    viii. New ticket takes files, uploaded after the ticket is raised; not when the Files tab is hidden.

110. 15-16 Dec. Half-typed forms are kept (Nishita, #148-#153). No migration.
    i.    A draft per person and form in this browser, for `portal.ini draft_hours` (8). "Draft restored · Discard" shows; it
          is cleared when sent, cancelled or logged out.
    ii.   Never kept: passwords, PINs, OTPs, card and UPI fields, picked files. No drafts on login, the mailing PIN, public
          website forms and search boxes. The mailing page has its own older draft.
    iii.  A form with React state uses `useDraft`, one that reads its fields from the page uses `useFormDraft` (`shared/lib/`).
          An edit form's name has the record id, and `ready: false` until it is loaded.
    iv.   Leaving a page with unsaved typing asks "Leave anyway?" (`leave-guard.ts`). The browser's Back button isn't caught:
          the draft covers it.
    v.    A click on a menu group's name opens its first page this person may open; the arrow only opens and closes it.

111. 22-23 Dec. A × at the top right, not a "Back" button (Nishita, #197, #198). Pages opened from another page's options use
     `shared/ui/CloseBar.tsx`: attendance views, Meetings, Roles, Background jobs, Protected permissions, New / Edit user.
     Pages opened with `?from=` have the × on every screen size. It goes back to a safe `?from=` this person may open, else to
     the parent page, and asks "Leave anyway?" first. The open attendance view is in the address (`?view=leaves`).

112. 22 Dec. Chat has a new look (Nishita, #178). Styling only: colours `--chat-*` in `shared/ui/tokens.css`. Mine right in
     gold, others left in white, an @mention of me has a gold ring.

113. 22 Dec. Private label page is fast again (Nishita, #176). The 3D labels go to the graphics card at half size
     (`ART_SCALE`) and follow the brand box once typing pauses (`TYPE_WAIT_MS`, 300). A key press took 600 ms, now 88 ms.

114. 23 Dec. Permissions shown in 8 areas with short names (Nishita, #210, #211). No backend change.
    i.    On a person's page, when approving a sign-up, and as labels ("Leads 1/4") in Admin overview > Staff (view only).
    ii.   A new permission needs a short name in `PERMISSION_AREAS` (`features/roles/roles.ts`): a test fails without one.
    iii.  Ticket settings, Office TV and Manage roles are greyed for one person: only through a role.

115. 26 Dec. Holidays from a file (Nishita, #230, #231). No migration.
    i.    Holidays > Upload file (.xlsx or CSV with Date and Name), a preview of every row, then the good rows are saved all or
          none. Permission `calendar.edit`, limits in `config/holidays.ini`.
    ii.   Dates are day first (05/06/2026 = 5 June). Past dates are allowed with a warning; a date already saved keeps its name.
    iii.  It gives leave back exactly as adding by hand does. `services/sheet_file.py` reads Excel / CSV, for lead files too.

116. 29 Dec. Announcements to all staff (Nishita, #235; migration 0084). Admin > Announcements.
    i.    "Just read" or an "I have read this" button; bell, and email if ticked. Both have only the title and a link, so "read"
          means opened in the portal. The sender sees who has read it, by name; the super admin sees all.
    ii.   Protected permission `announcements.send`: only the super admin at first, given person by person.
    iii.  Goes to everyone active when it is sent (not the sender); who joins later doesn't see it. Can't go out twice, be
          edited or be taken back. `config/announcements.ini`, `modules.ini announcements`.

117. 16 Dec. Monitoring upgrade (Kunal, #164, #165; monitoring server #15; migration 0071).
    i.    Breaks: 60 minutes a day (`breaks.ini daily_limit_minutes`). No new break once they are used; the job `break_limit`
          ends a running one 5 minutes later (`limit_grace_minutes`).
    ii.   Daily idle lock, on the monitoring server: a laptop locks after 75 idle minutes in a day, then after every 15 more.
    iii.  Install links work any number of hours up to 10 years, or never expire; unused ones can be listed and cancelled
          (admins).
    iv.   Meetings: a meeting counted as work, with no tracking and no lock. **Switched off 29 Dec** (Nishita, #234:
          `meetings = off`, empty `meetings.ini unlock_reasons`): laptops are tracked and can lock during meetings. Old
          meetings stay in the database. Removing the code: backlog R203.

118. 22 Dec. Profile photo instead of initials (Kunal, #184): top bar, sidebar and chat. The newest picture in the person's
     profile files; initials if there is none. `GET /chat/photos`, any logged-in staff member. Changes decision 93.

119. 23 Dec. Lead agent in the portal (Kunal, #208, #209; migrations 0079, 0080). The lead platform is a separate project with
     its own database and agent; the portal shows it and works it.
    i.    Send to portal: the platform sends a lead, it becomes a buyer record (`source = lead_agent`) that auto-assign gives
          out like an imported one, with the same duplicate rules. The call is signed with `LEAD_AGENT_SECRET`, no login.
    ii.   Menu: one link, Lead finder, with tabs Prospects, Search tasks, Reports, Agent. `/api/v1/lead-harvest/` passes each
          call on, signed as the person (`LEAD_PLATFORM_URL`). Lead platform down = 503.
    iii.  `harvest.view` reads, `harvest.work` changes, `harvest.manage` = manager there; `records.lead_agent` shows which
          records came from the agent. 0080 gave all four to everyone with `assign.manage`. The CSV also needs
          `leads.download`. Every change has an audit row.
    iv.   A lead is in one list: Review queue first, else Active demand (a buy request or tender), else Prospects (has a
          contact), else Needs contact.
    v.    `modules.ini`: `lead_harvest = on` since 29 Dec (#237, whoever has a `harvest.*` permission), `lead_agent = admin`.

120. 28-29 Dec. Admins lock, unlock and restore a laptop (#233, #236; monitoring server #16, #17). Employee Monitoring > Laptops.
     No migration here, no new agent.
    i.    Lock has an optional message (300 characters; agent 0.2.0 locks but shows its own text). It works off duty and on
          breaks, and checking out never opens it. Unlock also opens an automatic lock and approves a waiting request.
    ii.   Only an admin linked to an owner / HR / IT monitoring account, never for their own laptop. Requests about such a lock
          go to admins only, not to the manager; the office TV shows no name.
    iii.  Restore (Show removed) brings a removed laptop back with the key it has: nothing to install, old records stay, no
          lock. Refused if the person is not active or the laptop was added again. Why: on 28 Dec a removed laptop stayed on
          its lock screen.


---------------------------------------------------------------------------------------------------

## 5. How the code is laid out

1. Backend: `backend/app/`

   i.    `core/`: settings (`config/`), database, login security, permissions, errors, logs, rate limits, file storage.
   ii.   `models/`: database tables.
   iii.  `schemas/`: shapes of API input and output (Pydantic).
   iv.   `services/`: business rules and audit rows. All the real logic is here.
   v.    `api/v1/endpoints/`: thin routes. Read the request, call a service, return the result.
   vi.   `jobs/`: the background loop.
   vii.  `knowledge/kjs_facts.md`: Koko's facts (now also editable in Admin > Koko).
   viii. `alembic/versions/`: migrations 0001 to 0084 on `main` (29 Dec; 0048a follows 0048, 0049 follows 0048a). Check open PRs before taking a number.
   ix.   `backend/CLAUDE.md` and `frontend/CLAUDE.md`: how to run, test and typecheck each part.


2. Frontend: `frontend/src/`

   i.    `app/[locale]/(public)`: website pages. `app/[locale]/(employee)` and `(admin)`: portal pages.
   ii.   `shells/site` and `shells/portal`: the frames (header, footer, sidebar, bell). Colours: the website's in
         `shells/site/tokens.css`, the staff portal's in `shared/ui/tokens.css` (decision 79).
   iii.  `features/<name>/`: one folder per feature, with `index.ts` as its front door (decision 69).
   iv.   `shared/ui` and `shared/lib`: parts and helpers used by many features; `shared/lib/api.ts` is the API
         client and the shared types (each feature has its own `api.ts` for its types and calls).
   v.    Rules: `frontend/CLAUDE.md` item 6, checked by `frontend/tests/boundaries.test.mjs`.


3. Other folders

   i.    `config/`: the `.ini` settings files, one per feature (decision 56).
   ii.   `scripts/e2e/`: end-to-end tests (see its README).
   iii.  `.github/workflows/ci.yml`: tests on every push.


4. How a request travels

   i.    Browser → Next.js on port 3000 → `/api/*` is forwarded to FastAPI on port 8000.
   ii.   The login cookie is called `kjs_session` (httpOnly).
   iii.  Every write request must carry the header `x-requested-with`.



---------------------------------------------------------------------------------------------------

## 6. Business rules to never forget

1. Working days are Monday to Saturday, minus holidays. Sunday is off.

2. Times are stored in UTC and shown in IST.

3. The audit log is written in the same database transaction as the change. A trigger blocks editing or deleting it.

4. Every API route checks a permission, and has a test for the allowed AND the forbidden user.

5. Order board code looks like `ABC117-3`. 5 steps by default.

6. Board alerts at 50%, 85% and 100% of a step's time, each sent once only.

7. Deleting a file needs approval (decision 34). Order board rules: decisions 33 and 37.

8. Leads have no response timers (13 Dec, decision 91). Deadlines run on tickets (Ticket SLA, `config/tickets.ini`).

9. Koko answers only from KJS content. It never gives prices.

10. Every public form has a consent tick (DPDP Act 2023). Visitor IPs are stored only as hashes.



---------------------------------------------------------------------------------------------------

## 7. Screen names we use

1. Website: P1 home, P2 category, P3 product, P5 visitor form, P6 partners. (P4 importer pages = Stage 2)

2. Employee: E1 My day. (E2 buyer account = Stage 2)

3. Admin Stage 2 screens: A1 to A7. (Not to be confused with assumptions A1–A52 in the backlog.)



---------------------------------------------------------------------------------------------------

## 8. People and contacts

1. KJS: +91 97037 35666, contact@kjsindia.com

2. Manager / approver: (name pending)

3. IT contact for the server: (pending)



---------------------------------------------------------------------------------------------------

## 9. Session log (newest first)

1. 13-29 Dec 2026 (theme, tickets, form drafts, permissions list, holidays file, announcements; Nishita. Laptop lock and restore)

   i.    PRs #83, #84, #86, #125, #126, #146, #148-#154, #176, #178, #197, #198, #210, #211, #230-#236. Decisions 108-116, 120;
         backlog section 47.
   ii.   After pulling: `alembic upgrade head` (0059 to 0061, 0070, 0084).
   iii.  Server: `config/holidays.ini` and `config/announcements.ini` are new, `modules.ini` has `announcements = on` and
         `meetings = off`; copy `deploy/nginx/default.conf` and reload nginx (holiday files up to 11 MB). The monitoring server
         (#16, #17) goes first. The super admin logs out and in once to get `announcements.send`.
   iv.   Many of these pages were not looked at in a browser yet (backlog R197).

1. 15-23 Dec 2026 (monitoring upgrade, profile photos, lead agent; Kunal)

   i.    PRs #164, #165, #184, #208, #209. Decisions 117-119; backlog section 48.
   ii.   After pulling: `alembic upgrade head` (0070, 0071, 0079, 0080). #165 renumbered ticket_comment_reads from a second
         0066 to 0070.
   iii.  Server: the monitoring server first (#15). Lead agent steps: backlog R205.

1. 23-24 Dec 2026 (error alerts by email, portal menu, KJS Bot does the work; Vineet)

   i.    PRs #213-#226. Decisions 105-107; backlog section 46.
   ii.   After pulling: `alembic upgrade head` (0081 to 0083), and `STAFF_BOT_KEY` and `STAFF_BOT_MODEL` in `.env`.
   iii.  Server: the same two lines in `deploy/.env`, then `./deploy.sh` (it pulls the config and runs the migrations).
   iv.   The backend tests ran in CI. The bot was not clicked through in a browser yet (backlog R194).

1. 22-23 Dec 2026 (HR fixes by permission, Leave Management System, breaks on My activity; Vineet)

   i.    PRs #185-#196, #199, #200, #204-#206. Decisions 101-104; backlog section 45.
   ii.   After pulling: `alembic upgrade head` (0073 to 0078).
   iii.  Server: also copy `config/leave.ini`, the `leave` line of `modules.ini` and the `report_page_size` line of
         `config/attendance.ini`.
   iv.   The backend tests ran in CI. None of these pages was clicked through in a browser yet (backlog R189).

1. 15-22 Dec 2026 (office TV screen, Tasks & Track list and one assignee, add a lead, Permissions box; Vineet)

   i.    PRs #156-#163, #173-#175, #180, #181. Decisions 97-100; backlog section 44.
   ii.   After pulling: `alembic upgrade head` (0066 to 0072; 0070 and 0071 are other people's).
   iii.  Server: also copy `config/screen.ini`, the `screen` line of `modules.ini` and the `min_fields` line of
         `config/leads.ini` (without that line the default, 2, is used).
   iv.   The backend tests ran in CI. The TV page and the new ticket list were not checked by eye yet (backlog R183, R184).

1. 14 Dec 2026 (Activity log in pages, chat upgrade; Kunal)

   i.    PRs #124 (audit pages) and #127-#130 (chat, stacked). Decisions 92-93; backlog section 42.
   ii.   After pulling: `alembic upgrade head` (0062, 0063) in `backend/` and `npm ci` in `frontend/`.
   iii.  The shared Neon dev database was upgraded 0045 -> 0060, then 0060 -> 0062, to test the branches
         (Kunal approved). Tell Vineet: a branch with older code may not match it any more.
   iv.   CI fixes: live chat tests skip keep-alive pings (`tests/helpers/chat.py next_event`); the "offline"
         announce now runs as its own task (`chat_sidebar.announce_later`), because a cancelled socket handler
         took the awaited one down with it. Cleanup lists know `chat_reactions` and the chat file owners.
   v.    Backend tests were not run locally (no Docker) and no page was checked in a browser: CI only.

1. 13 Dec 2026 (one Leads page, one row per buyer, no lead timers; Vineet)

   i.    PRs #77 (buyer = person), #78 (staff read the list), #79 (the page and the look), #81 (no lead timers).
         #78, #79 and #81 were stacked and merged into their base branches, so #82 brought them to `main`.
         Lesson: point stacked PRs at `main` before merging. Decisions 90-91; backlog section 41.
   ii.   After pulling: `alembic upgrade head` (0058). Server: remove any `KJS__SLA__*` line from `.env`.
   iii.  Each PR had up to two review rounds (crucial fixes only); a throwaway PR (#80, closed) broke three
         fixes on purpose and five tests caught them.

1. 11-13 Dec 2026 (jobs on, job fixes, jobs page, protected permissions, outcomes, batch tickets, leads page;
   Vineet)

   i.    PRs #45, #49, #51, #55, #58, #61, #63, #65, #66, #69, #71, #72, #73, stacked, pointed at `main` and
         merged in order with "Create a merge commit" (13 Dec). Decisions 84-89; backlog R148 done, R153-R164.
   ii.   After pulling: `alembic upgrade head` (0049 to 0057). Server: pending emails from when jobs were off
         were marked skipped before #45 went live.
   iii.  Each PR was code-reviewed until no crucial finding was left (crucial = data loss, a failed save, or
         people blocked); the rest is in backlog section 40. Every two PRs, a throwaway PR broke the fixes on
         purpose to check the tests catch them (#68, #74, #75; closed).
   iv.   Dependabot: #3 (actions/checkout 7) merged; pytest 9, the minor-and-patch group, TypeScript 7 and
         Tailwind 4 closed (R164); #4 (setup-uv 7) waits for green CI.

1. 11 Dec 2026 (Tickets; Nishita)

   i.    PRs #46-#48, #50, #52, #53, #56, #57, #59, stacked and merged in that order. Decision 81; backlog
         R147-R148. Each was code-reviewed until no crucial finding was left.
   ii.   After pulling: `alembic upgrade head` (0048_tickets, 0048a_ticket_sla_from).
   iii.  Race tests found two deadlocks; Postgres `now()` is the transaction's start time (kb "now() in Postgres").

1. 10 Dec 2026 (Excel / CSV preview in the browser, Manage employees search; Vineet)

   i.    PRs #43, #44 (#42 closed unmerged). Decisions 82-83; backlog R149-R152.
   ii.   A deploy hung at `npm ci` because one package came from outside npm; earlier deploys reused cached
         packages, so nobody noticed.
   iii.  npm test 224 pass, tsc, lint 0 errors; CI checks the build.

1. 4-10 Dec 2026 (Lead Harvester removed, chat for all, staff portal new look, names open a day; Vineet)

   i.    PRs #197, #199 (vineet110/kjs_m) and #24-#34, #38, #39 (Kjs-v/kjs-global-site). Decisions 77-80;
         backlog R144-R146.
   ii.   #24-#34 were stacked; after #24 merged they were all pointed at `main` (each PR's page then shows the
         ones below it) and merged in order with "Create a merge commit".
   iii.  Every PR had an independent review; #39 took three rounds (the address hidden from Next's router, then a
         race between typing and tab clicks, then a search that stuck for the whole browser tab).
   iv.   CI hung three times with no timeout: cancel and re-run.
   v.    Python files are checked out with CRLF: string edits must keep the line endings.
   vi.   The repo was made public to get free CI minutes (R145).

1. 4-10 Dec 2026 (Auto Mailing, Employees window, password eye, ESLint, mailing translate; Nishita)

   i.    PRs #200, #209-#218 (vineet110/kjs_m) and #16, #36, #37 (Kjs-v/kjs-global-site). Decisions 73-76;
         backlog R141-R143. Since 9 Dec all work goes to Kjs-v/kjs-global-site.
   ii.   Employees window: 6 stacked PRs; step 6 found and fixed 5 edge cases (only `people.manage` could not open
         it, birthday "today" in UTC, a fixed 7-day "soon", Escape in a picker closed the window, losing Manage
         access left an empty tab).
   iii.  Mailing translate (#37, replaces #35): a language click translates from whatever language the text is in
         (Chrome's language detector; through English when Chrome has no direct pair). A draft keeps its language
         after a reload; editing the translation drops the old English copy. Initials instead of the Google photo.
   iv.   ESLint first run: 114 problems in 70 files, `--fix` fixed none; the 10 small errors fixed by hand.
   v.    After pulling a main that adds a package (`three`), run `npm ci`.

1. 28 Nov - 3 Dec 2026 (monitoring, breaks, bell, frontend restructure, new website, roles; Vineet, Nishita)

   i.    PRs #146-#195 merged. Decisions 65-72; backlog A112, A113, R132-R139.
   ii.   Laptop monitoring linked to the CRM (#147, #148) and its screens (#161, #167-#172, #194). Breaks (#156-#164).
   iii.  The host nginx config is in the repo (`deploy/host-nginx/`, #153); `server_tokens off` on the server.
         `X-Forwarded-For $remote_addr` was already set, so R121.i needed no server change. Cloudflare steps for
         the host nginx in `deploy/README.md` 1.v (#154).
   iv.   Frontend restructure R1-R4 (#173-#179) and the new website D0-D10 (#180-#190, #192, #195), roles P1-P2
         (#191, #193), all as stacked PRs, each with 3 review passes. Plan: `uiRestructUpdate.md` (local, not in
         git). Still to do: P3, log in as each role on UAT and check what it can and can't open.
   v.    Backend suite: 1,380 pass (run in batches of 8 files: this PC has about 4 GB free).
   vi.   Neon was at 0036 on 3 Dec while the code needs 0044 (pages give a 500 on `client_packs`): back up, then
         `alembic upgrade head`, before testing locally against Neon.
   vii.  `conftest.py` blanks the MONITORING settings: with a filled-in `.env`, tests had pushed fake attendance
         to the real monitoring server (#165).

1. 28 Nov 2026 (config comments, Firebase clean-up, staff reset, Vineet)

   i.    Every `config/*.ini` says the allowed values and the default for each key (#146, comments only).
         A misspelt key name is ignored without an error (only `modules.ini` refuses it).
   ii.   Firebase: the 998 `autotest.*` test logins deleted with an Admin SDK script; 18 others kept.
   iii.  Staff reset script (#149, decision 64) and email checks back on (#150, decision 55).
   iv.   On the server until the reset: `KJS__APP__REQUIRE_VERIFIED_EMAIL=false` in `deploy/.env` while
         testing (a `.env` change needs `up -d backend`), removed after `reset_staff --apply`.

1. 27–28 Nov 2026 (CodeRabbit leftovers, go-live checklist, Vineet)

   i.    CodeRabbit's 57 comments on #112–#140 read: about 30 already addressed, 5 already fixed on main, the
         important ones fixed in #142 (item text can't hold "|" or line breaks, bad stored items skipped, a
         phone-only import row matches a saved buyer, API errors are `no-store`, nginx cache lock 15 s,
         Reveal checks once per frame). Tests written first: 9 of 16 failed on the old code. The rest:
         backlog R124.
   ii.   Latest main (a61a530) tested: backend 826 pass, frontend type check, 80 tests and build pass.
   iii.  Neon migrated 0033 -> 0036 (the local backend failed on `leads.reopened_at`).
   iv.   Firebase authorized domain twins.kjsindia.com added. Firebase reset/verify emails: Firebase answers
         "sent" for every email (enumeration protection); only accounts in Firebase > Users get a mail, and
         Firebase's own sender often lands in spam. Fix after go-live: backlog R126.iv.
   v.    Decisions: backlog R125. After go-live: backlog R126.

1. 26–27 Nov 2026 (UAT testing, go-live PRs #112–#140, Vineet, all merged 27 Nov)

   i.    UAT test on twins.kjsindia.com, 26 Nov. E2E (Playwright): 313 pass, 12 fail, 11 blocked, 23 manual
         (359). Cross-browser: 231 pass, 21 fail. Load (k6): fine at 300 users, slow at 600, fails at 1000
         (pages were never cached, now fixed by the 10 s page cache, #140). 20k leads: pass. OWASP ZAP:
         0 High, 2 Medium, 5 Low, all fixed in #112, #114, #139. 9 extra bugs found outside the test cases.
   ii.   Reports: `C:\VINEET_WORK\kjs_KT and testing\testing\` (`KJS_E2E_Master_Report.xlsx`,
         `KJS_Extra_Bugs.xlsx`, `bug-screenshots\`).
   iii.  Test data left on UAT for a manual clean-up: about 20k AUTOTEST leads, about 1,000 AUTOTEST staff (each
         with a Firebase login), test slides, logos, offers, 72 extra products, the ZAP admin (id 49).
         `lead_rate_per_hour` is still 200: set it back to 5, then run TC-ENQ-19.
   iv.   Go-live moved to 1 Dec (decision 63).
   v.    PRs: security headers and real visitor IP (#112), config safety (#113), website fixes (#114),
         backup alerts (#115), mobile polish (#117), CSP for cdn + COOP/CORP + JSON errors (#139), page cache
         (#140), portal/admin (#121), leads of a disabled employee (#122), code-review items (#120, #123–#130,
         #132), Koko budget in the DB (#133), Koko uses its saved chat (#134), photos shrunk (#135),
         harvester (#136, #137), catalogue items (#138). Backlog and codeReview lines updated (#131).
   vi.   Migrations 0034, 0035, 0036: run on the server with both database URLs set (backlog R121).
   vii.  #116 and #118 were closed by GitHub when #112's branch was deleted on merge; re-raised as #139, #140.
   viii. Jewellery-store test cases are ready but not run (separate project, Nishita's repo):
         `C:\VINEET_WORK\kjs_KT and testing\e-comm-testing\Jewellery_Store_Full_Test_Cases.xlsx`.


1. 19 Nov 2026 (Home page refresh, Vineet, PRs #103, #107, #105, #106 merged 19 Nov)

   i.    Four stacked PRs: look and motion, admin hero, partner logos + pop-up activity, the site talks.
         Decision 61; backlog section 28.
   ii.   Each PR: plan, own code review, CodeRabbit round (Pillow raised to 13.0.0 for two advisories).
   iii.  #104 was merged into its stacked base after #103 had gone to main, so B1 missed main; #107 brought the
         same branch to main. Lesson: retarget a stacked PR to `main` before merging it (kb: Stacked pull
         requests).
   iv.   Migrations 0032, 0033 run on Neon right after the merge.


2. 18 Nov 2026 (Website insights, Vineet, PR #100 merged 18 Nov)

   i.    Reports > Website insights: what visitors view, search and click. Decision 60; backlog section 27.
   ii.   Two reviews (our code review 10 findings, CodeRabbit 27), fixed in one round; funnel panel dropped.
   iii.  Migration 0031 run on Neon right after the merge (Render does not run migrations).
   iv.   Lesson: a "top 10" list cut early also cuts any total worked out from it; count totals separately.


3. 18 Nov 2026 (coffee-only switch, Nishita, PRs #93, #97, #99 merged 18 Nov)

   i.    #93: a photo picker in Admin > Products > Add; cards show the first public uploaded photo.
   ii.   #97: Show/Hide per category, migration 0030 (Tea hidden). #99: the site follows the switches.
         Decisions 58, 59; backlog section 26.
   iii.  Two review rounds each, tests written first. Lesson: work out related values from one read, or
         two answers can disagree (a switch's own value and "visible").
   iv.   To go coffee-only: Hide Confectionery, Health drinks and Instant drink powders in Admin.


4. 18 Nov 2026 (config per feature + whole-repo review, Vineet, PRs #90, #91 merged 18 Nov)

   i.    #90: backlog sections 21-23 (security, tooling, scaling) from a senior review of the whole repo.
   ii.   #91: 7 new ini files (chat, leads, attendance, notifications, harvest, boards, analytics), new keys
         in 4 more; nginx lets the lead file routes take 26 MB. Decisions 56, 57.
   iii.  Two own reviews + one CodeRabbit round. Lesson: a `Field(max_length=...)` or a `Query(le=...)` is
         fixed when the code loads; a tunable limit needs a validator or a check that reads `cfg()`.
   iv.   Monitoring PRs #83-#85 parked; they rebase on #91 when work resumes.


3. 13–14 Nov 2026 (Firebase login, Kunal, PR #77 merged 14 Nov)

   i.    Three review rounds. Fixed: approve re-enables the Firebase account, Google errors 401/503 never 500,
         a reset ends old sessions, half-finished sign-ups, double clicks, a Profile password change that
         logged you out after 5 min. Decision 52.
   ii.   Lessons: "it imports" doesn't catch a missing name inside a function; CI had been red since the first
         push, check it after every push (logs need a GitHub sign-in).


4. 13–14 Nov 2026 (lead files, Excel / CSV, bulk import, Extra Info, spinners, complaints, Nishita,
   PRs #74, #78, #79, #80 merged 13–14 Nov)

   i.    #72 was merged then reverted (#73); #74 = #72 again + filling a lead from Excel / CSV.
   ii.   #75 merged into `feat/lead-files-excel`, not `main` (the old branch was never deleted), so #78
         carried bulk import + Extra Info to `main`. Decisions 53, 54.
   iii.  Spinner inside 12 buttons that wait for the backend (#79), no new dependency.


6. 14 Nov 2026 (review fixes for #77 and #80, Vineet, PR #81 merged 14 Nov)

   i.    #77 (0024, 0025) and #80 (0026) both built on 0023: two migration heads. 0026 now builds on 0025.
   ii.   Render had already deployed both, but Neon was at 0023 (logins at risk): Neon upgraded to 0026 at once.
   iii.  Also: the complaint upload error lists only picture types; the session check allows 10 s clock skew.


7. 13 Nov 2026 (employee management and live updates, Vineet, PR #76 merged 13 Nov)

   i.    Reject with reason, per-person permissions, job titles, Manage employees tabs, `/employee/updates`.
         Migration renumbered 0021 -> 0023 after #78's 0022. Decision 50.
   ii.   Two CodeRabbit rounds + own review. Lesson: never edit files with PowerShell Get-Content /
         Set-Content (broke ✕ ☰ … and added byte-order marks); use Python or the editor.


8. 10 Nov 2026 (KJS Chat, harvester security, Vineet, PRs #55 and #62 merged 10 Nov)

   i.    Chat built in 5 planned days (decision 48), 3 review rounds. Second round lesson: fix the one shared
         rule, not the place the bug showed; tests that copy the reported case miss the next one.
   ii.   #53 (Lead Harvester) merged before its fixes on purpose; #62 fixed the secret leak and SSRF (decision 49).
         `main` was not deployed in between.
   iii.  Sidebar renames (#54, #63) checked after merge: api 196, browser 74. `sidebar_e2e.mjs` has one test
         fault, not an app bug (backlog R58).


9. 10 Nov 2026 (phase switches for the portal, Nishita, PRs #58 and #60 merged 10 Nov)

   i.    `config/modules.ini` switches portal areas on / admin / off (decision 47). Planned, reviewed for risks
         first (leads kept always on, rules between areas, typos refused), then built in two PRs.
   ii.   Vineet's Chat (#55) and Lead Harvester (#53) became two more areas when merging main. A route switch
         broke the chat WebSocket (checked), so the live connection checks the area itself.
   iii.  CI caught `module` as a log field name (Python reserves it). A new test fails CI on a typo in
         `config/*.ini`: at start-up a broken file means the defaults, i.e. every area on.
   iv.   #59 (screens) merged into #58's branch, not main (merged 10 s after #58); brought in again as #60.
         Follow-ups: backlog R54 (e2e check), R55 (`admin` level and auto-assign).


10. 10 Nov 2026 (config folder walkthrough, Nishita, PR #56 merged 10 Nov)

   i.    Every `config/*.ini` file explained; clearer comments in `sla.ini`, `features.ini`, `logging.ini`,
         `koko.ini`. Values changed on purpose: decision 46.
   ii.   CI failed once: `test_escalation_once_per_breach` read the live `sla.ini` and expected a 10-minute
         grace. Fixed by pinning the numbers in the test, not by changing the config back.
   iii.  Found: `storage.ini` `allowed_types` can only remove file types (backlog R53).


11. 9 Nov 2026 (go-live safety, Vineet PRs #42–#45, Nishita PR #41, all merged 9 Nov)

   i.    A whole-repo audit before real data: no business row is ever hard-deleted, every migration only adds;
         but uploads in R2 had no backup and the database backup sat on the same disk (decision 39).
   ii.   Fixed: off-site backup, attendance hours, double taps, failed uploads (#42); secrets out of the API,
         `/healthz`, a failed restore keeps the app stopped (#43); IPv6, office and lockout limits (#44); lost
         emails, switched-off features, a disabled person's batch, partial edits (#45); error pages, time
         limits, no endless "Loading…", typed text kept on a failed save (#41). Code review CR2–CR11 done.
   iii.  Each PR got a code review; findings were checked one by one and only the real ones fixed.
   iv.   Not run after the last changes: the full `test-restore.sh` drill (Vineet: run it on the server).
         The first real off-site copy worked (2 test files to `kjs-bkp-prod`). Follow-ups: backlog R50.
   v.    Nishita, PRs #46 and #49: order boards checked in Chrome (R49 i); `scripts/e2e` now covers lead
         management, leave and shifts, and order boards; no app bugs found. e2e runs use `STORAGE_DRIVER=local`
         (a local `.env` with `r2` had sent test uploads to the real bucket: R50 iii). Login suite unsteady: R51.
   vi.   Nishita, PR #50: Koko answered every message "Sorry, I can't answer" (all 72 products went to Groq,
         over the free 8,000 tokens a minute). Now only the products that matter, plus catalogue cards
         (decision 45). The review's 10 findings were checked against the code, all real, all fixed.


11. 8–9 Nov 2026 (order boards review fixes, Vineet, PRs #35–#39 merged)

   i.    A code review of each PR found issues; all fixed on each PR's own branch and merged down the chain.
         Owner gets step and time alerts; double clicks ignored; CSV shows ₹ and Hindi; big sheets can't freeze
         the tab; Esc works in full screen; an odd audit row can't break History; only the owner brings new
         people onto a board; an older plan draft can't undo a newer change.
   ii.   New migration 0017 (audit_log index for History); the plan lock moved to 0018.
   iii.  Mistake: a manual `alembic` check ran on Neon (only `DATABASE_URL` was set, see decision 38). Only the
         two new migrations went up and down; no data lost. Neon was put back to 0016, then migrated to 0018 after
         the merge. Backend 241, unit 42 pass.


13. 7 Nov 2026 (order boards overhaul, Vineet, PRs #35–#39)

   i.    #35 people, owner, step heads (migration 0016: `board_people`, `board_members.is_head`); #36 screens
         (summary card, timeline, tabs Steps / Files / People, board list filters); #37 file preview (PDF, images,
         Excel, CSV, Word, text; side panel or full screen); #38 History tab; #39 edit the plan + owner's lock
         (migration 0018 `order_boards.plan_locked`). Decisions 33–37.
   ii.   Checked in Chrome on a local copy of the database (not Neon). Not checked: phone width, and the review
         fixes in a browser (backlog R49).


14. 6 Nov 2026 (site pictures on R2, Vineet, PR #32)

   i.    97 images and 245 flags uploaded to the public bucket `kjs-site-assets` with the same paths as
         `frontend/public/` (with our own `R2Storage`; the dashboard's folder upload dropped the paths).
   ii.   All 767 pictures on the main pages load from R2 with the setting on; with it off, nothing changes.
         Decision 32. Before go-live: `cdn.kjsindia.com` (backlog R48).


15. 7 Nov 2026 (attendance one sidebar + seed fix, Nishita, PR #34)

   i.    The attendance page's own dark left bar is gone. Views (List / Tabular / Calendar / Overtime) in the •••
         menu; the four sections and "+ Apply Leave" in a white bar at the bottom. List view text one step bigger.
   ii.   `python -m app.seed` crashed with a circular import (auth_service → file_service → app.jobs →
         board_service → file_service), found by Vineet after PR #33. Fixed (decision 31); new
         `tests/test_imports.py` imports each entry point in a fresh Python. Backend 216 pass.
   iii.  `PortalShell.tsx` still has its `isAttendance` layout checks (backlog R47).


15. 6–7 Nov 2026 (lead management + User Creation Form, Nishita, PR #33 merged 7 Nov)

   i.    Sidebar group "Lead Management": Contacts, Tasks, Koko Lead, Internal lead. Same pages for admin and staff;
         `leads.view_all` sees every lead, others their own + unassigned.
   ii.   Contacts table (from the LEMAI screenshot) and contact page: pipeline New / Contacted / Closed, tabs
         Info / Notes / Task / Timeline / Proposals. Tasks on a lead are tasks with source `lead`, so they also
         show on the Tasks page. Internal leads: source `internal`, assigned to and created by that person.
   iii.  Admin Users page and User Creation Form (`/admin/users`, `/admin/users/new`, `/admin/users/<id>`) with a
         live profile card; the same card on the Profile page. Photos are files owned by `("user", id)`.
   iv.   Migration 0015 (users: employee_code, branch, reporting_to; leads: created_by).
   v.    Two review rounds fixed: reporting loops, photo access, duplicate email (409), optional "reporting to",
         IST due times, contact grouping (decisions 27–29). Backend 206 pass.


17. 5 Nov 2026 (home look, popup, card hover, Nishita, PR #27 and #30 merged 5 Nov)

   i.    Home: taller banner, item count in the stats box, Best sellers on a white band, dark "How it works",
         chocolate picture under the category menu. Tried floating pack photos without cards: looked worse, undone.
   ii.   "Let's connect" popup (`ConnectPopup.tsx`, decision 26): message drafted from the open page; card on
         desktop, bottom sheet on phones. Testing: use a new tab, or `sessionStorage.removeItem('kjs-connect')`.
   iii.  Product cards grow 20% on hover towards the free side (`hover-grow` in `globals.css`,
         `HoverGrowSides.tsx`); only with a mouse at 768 px+, no animation with reduced motion.


18. 3 Nov 2026 (admin redesign, Nishita, PR #17 merged 3 Nov)

   i.    Account menu (initials, name, role, My profile, Log out) in `components/portal/AccountMenu.tsx`. Log out
         asks first (native `<dialog>`), and the login page says "You've logged out safely" once (`?bye=1`).
   ii.   Overview: greeting by India time, quick actions you're allowed to use, 6 tiles with links
         (`StatTile.tsx`). `/admin/stats` also sends `leads_this_week` and `leads_last_week`
         (`lead_service.weekly_counts`).
   iii.  Sidebar groups (My work / Admin / People / Sales / Website / System) with icons
         (`components/portal/icons.tsx`, plain SVG), an Approvals count, open / close, and drag or arrow keys to
         reorder (`SidebarNav.tsx`, `lib/nav-order.ts`). Toasts (`Toast.tsx`) and empty states (`portal/ui.tsx`).
   iv.   The loaded account is remembered per tab in `lib/portal-session.ts` and forgotten on the login page and
         on log out; an answer asked before the last forget is ignored, so a new login never shows the old person.
   v.    Two review rounds, all must-fix points fixed. Unit 34, backend 177 pass. Follow-ups: backlog R42.


18. 2–3 Nov 2026 (UI steps 4 to 7, Nishita, PR #16 merged 3 Nov)

   i.    Step 4 partner page: "Referral partner", "Who can apply", "How it works", "What your buyers can order"
         (live categories, hidden if they don't load). The made-up referral link card is gone.
   ii.   Step 5: "Best sellers" row on the home page; Recommended doesn't repeat them, but still learns from
         them (`recommend(..., exclude)` in `lib/history.ts`).
   iii.  Step 6: `products.offer_percent` (migration 0012, checked 1 to 90 in the database too), `OfferBadge.tsx`,
         "Offer %" in Admin > Products. Hide / Show sends only `is_active`.
   iv.   Step 7: `components/public/CountryPicker.tsx` (`PhoneInput`, `CountrySelect`), `lib/countries.ts`,
         `lib/countries-data.ts` made by `scripts/make_countries.py` (from `phonenumbers` + Node's country names;
         run it again after upgrading phonenumbers). On the enquiry, partner, Koko, sign-up and profile forms. A
         saved phone is sent back unchanged until edited; an old remembered phone that fails the check is
         forgotten ("Please re-enter your phone number").
   v.    Product fields are written once in `schemas/catalog.py` and shared by add and edit.
   vi.   Two reviews by Vineet and one of our own. Backend 176, unit 29, API 114, browser 55 pass.


19. 30 Oct – 3 Nov 2026 (CR1 restore fix, Vineet, PR #13 merged 3 Nov)

   i.    `restore.sh` order: read both backups in full (app still running), stop the app, safety backup,
         unpack files aside, replace the database in one transaction, swap files, migrations + rights,
         start the app and check its health.
   ii.   "Nothing changed" only when psql proves the rollback (exit 3), or a marker table made just before the
         database step is still there. "Restore done" only after a passing health check. If the database
         step ends unknown, the app stays stopped. A second Ctrl+C can't stop the clean-up.
   iii.  Every failure after the data changed prints the undo command. It is also added to
         `BACKUP_DIR/restore-undo.txt` (one entry per restore, newest last). A restore refuses to start while
         an earlier one is still running inside the database.
   iv.   `backup.sh` reads the whole dump before keeping it, and works with the backend down.
   v.    `deploy/test-restore.sh` (192 checks) is the check for any change to these scripts. It refuses to run
         if `deploy/.env` exists, so it can't touch the server. It takes about 35 min: close Chrome and
         VS Code first (16 GB laptop), or run it in 2 parts.
   vi.   8 review rounds. From round 5 on, only items that fail our rule (a real input gives a wrong result,
         the harm is realistic, a test can show it) were fixed; the rest went to `backlog.md` CR1.


21. 2 Nov 2026 (PR #14 review, Nishita, branch feat/uiUpdates-home)

   i.    Two review rounds fixed: space above the green card; the stats box shows only with the real product
         count (else the quote card fills the column); every capability page linked from the footer is checked.
   ii.   New checks failed first (gap 0px; count missing when the condition was reversed). Browser 46, API 114,
         unit 12 pass.


22. 31 Oct 2026 (home removals, Nishita, branch feat/uiUpdates-home)

   i.    PR #12 (steps 1 and 2) merged. UI step 3: the home page no longer shows the Capabilities section or the
         "250+ products" line. The capability pages stay, linked from the footer, private-label and sitemap
         (the header links only Stick Pack Factory: backlog R39.iii).
   ii.   New check in `browser_e2e.mjs` (failed on the old code). Browser 40, API 114, unit 12 pass. The e2e
         database must be reset before a re-run (`reset_e2e_db.sh`), or the API test hits its own old products.


23. 31 Oct 2026 (sliding sidebar, Nishita, branch feat/uiUpdates-sidebar)

   i.    UI step 2: the staff sidebar is hidden until the menu button slides it in; the next click hides it.
         Computer: pushes the page aside, remembered per tab. Phone: slides over the page with a backdrop and
         its own close button. Escape closes it; reduced motion means no slide.
   ii.   Independent review found 10 points, all fixed. New check `scripts/e2e/sidebar_e2e.mjs` (25 checks),
         failed 13 on the old code. Unit 12, API 114, browser 38, login all pass.


24. 30 Oct 2026 (login spinner, Nishita, branch feat/uiUpdates)

   i.    Nishita's UI list split into 7 small PRs, lowest risk first (track 4d). Decisions: "Broker" becomes
         "Referral partner" (label only; the saved value stays `broker`); partner page uses real content only (no
         made-up commission numbers or testimonials); flags as files in public/flags; country picker only, the
         site stays English (D2); the phone code picker goes on every phone field.
   ii.   Step 1 done: a spinner on the login button, kept on until the next page has opened (useTransition), and
         on the portal's loading screen; "Try again" when the account can't be loaded (server error), instead of
         loading forever; tabs locked while busy. Shared `components/ui/Spinner.tsx`.
   iii.  Tested (first version): login checks 15/15 (the code before fails 5 of them); now 24, see v.
   iv.   PR #12 review (Vineet, 10 points, all real, fixed): `api()` takes a time limit (`timeoutMs`, built-in
         AbortSignal.timeout); the portal frame never loads forever (one status: loading / ready / error; 15 s
         limit; the error screen has Try again, Log out and an error code for support); the login gives the form
         back if the next page takes over 15 s (with an "Open it" link); a ?next= login link never leads back to
         the login page; one shared `components/ui/Loading.tsx` on every staff page; backlog item renamed R39.
   v.    The login checks are now in the repo: `scripts/e2e/login_e2e.mjs` (24 checks; on the PR's first version
         8 of them fail). Independent review of the fixes: 9 real, fixed; staff pages without error handling
         or a time limit go to backlog R40.
   vi.   Second review (Vineet, 31 Oct; the last round for this PR): 3 fixed before merge. `safeNext` refuses a
         path that becomes "//evil.com" once cleaned up (open redirect: "/..//evil.com"), and "/employee//login";
         `api()` turns a "success" it can't read (HTML from a proxy, a cut connection) into an error, never `{}`.
         First frontend unit tests: `frontend/tests/lib.test.mjs` (`npm test`, Node's built-in runner, no
         package; now also in CI): 12 checks, 5 of them fail on the code before the fix. His 7 follow-ups:
         backlog R40 and R41.
   vii.  Independent review of these fixes: 7 real, fixed. `upload()` had the same "unreadable success" bug:
         one shared answer reader now; the login-page check also catches encoded letters ("/employee/%6Cogin");
         no false "slow to open" notice when the page change ends but the login page stays.
   viii. Tested: unit 12/12, login checks 24/24, e2e API 114/114 and browser 38/38.


25. 30 Oct 2026 (code review PR redone, Vineet)

   i.    PR #10 was closed and the same work redone on top of PR #9 as PR #11, to avoid conflicts in the docs.
   ii.   Nishita's reviews of it found mistakes in the fix directions (CR1, CR2, CR11, CR13, CR27 and more), all
         corrected. Three rounds, one more than our limit, because wrong directions would have caused real bugs.
   iii.  Anything found after this goes straight into the real fix PRs. Next: CR1 as real code, failing test first.


26. 30 Oct 2026 (PR #9 fifth review, Nishita)

   i.    Vineet's fifth review: 1 blocking point, real, fixed. Products taken off the site stayed in the saved
         enquiry list and used up slots; adding a product could then silently remove one the visitor sees.
   ii.   Enquiry list rule NOW (replaces 1.ii of the fourth review): when the home page loads, the LATEST
         saved list is cleaned: products not on the site are removed, the newest 20 kept (not when the site's
         product list is empty). Adding never removes a product the visitor can see: if the saved list would
         go over 20 (products another tab added that this page doesn't show), only those go, oldest first.
         Trade-off (Vineet's call): a product another tab added from a newer site version is removed when this
         page loads; much rarer than products taken off the site.
   iii.  His other points (Reveal wrapper, Recommended leftovers, card components, kb.md notes): backlog
         R34 iv, R35, R36, R37. Small points from the review after this fix: R35 ii, R38.
   iv.   Tested: a logic test on the real helpers (19,356 checks incl. 7,836 random lists over the limit; it
         fails on two broken versions), browser checks 23/23 (this round, incl. Vineet's example, zoom and
         phone) + 30/30 + 20/20 + 12/12, e2e API 114/114 and browser 38/38. Independent review: 4 real, fixed.


27. 29 Oct 2026 (whole-repo code review, Vineet)

   i.    Full review of the repo at `7d117aa`, written up in `codeReview.md` (CR1–CR39). No security holes.
   ii.   One must-fix: `restore.sh` can empty the database and still say "restore done" (CR1).
   iii.  Ten should-fix (CR2–CR11): health check can't see a broken home page, backups need the backend running,
         no public error page, rate limits (IPv6, office IP, admin lockout), feature flags not enforced in the API,
         disabled user's batch stuck, emails lost when the mail server is down, superuser password in the API container.
   iv.   Nothing fixed yet. Suggested order: 5 small PRs (`codeReview.md` section 2). Tests were not run (test DB paused).
   v.    Review rounds kept finding bugs in the suggested code snippets, so they were removed: each fix is now a
         direction. New process in `prompt.md` section 6 (failing test first, at most 2 review rounds per PR).


28. 29 Oct 2026 (PR #9 fourth review, Nishita)

   i.    Vineet's fourth review: 9 points, all real, all fixed; his cleanups went to the backlog (R34).
   ii.   (REPLACED on 30 Oct, see the fifth review) Enquiry list rule: products this page doesn't
         know stay in storage (another tab may know them) and are just not shown; the saved list is capped
         at 20, keeping the NEWEST (whatever they are); the page shows and sends at most 20, so the message
         always fits the 4000-character form. Trade-off: with 19 shown + 1 only another tab knows, adding one
         drops the oldest shown product (rare: tabs open across a deploy with a full list).
   iii.  Reveal (repeat cards): two observers with one exact question each (more than 40px off screen →
         hidden; any part on screen → comes in). The 40px is more than the 32px entrance slide: found by a
         test, a card at the edge slid off, hid, came back… in a loop. Hides are drawn in one go (flushSync),
         so a very fast flick still replays the entrance.
   iv.   Recommended: cards always the same height (no Safari jump); a change during the first-load fade
         doesn't restart it. History: one listener for other tabs, always on once used.
   v.    Independent review of the fixes: 7 real, fixed. Tested: browser checks 21/21 (this round) + 30/30
         + 20/20 + 12/12 (incl. zoom 90%/110% and phone 390px), e2e API 114/114 and browser 38/38.


29. 29 Oct 2026 (PR #9 third review, Nishita)

   i.    Vineet's third review: 7 points, all real, all fixed. Back on home after visiting another page shows
         the latest list (cached snapshot dropped when nothing listens); the first-load fade keeps going when
         the list's one-time clean-up changes the picks (no jump); the enquiry form works on the list as it was
         when opened (frozen: what is shown, sent and removed); the 20 limit counts only products this page
         shows; another tab's newly saved value replaces this tab's memory fallback.
   ii.   Reveal redesigned: one animation (an entrance from above or below) for both modes. A hidden card has
         no "side"; the direction is chosen when it comes in, from the last real scroll movement. The side
         checks, their timer and page-size watcher are gone (no leftover timer).
   iii.  Independent review of the fixes: 8 real, all fixed (form stays open if another tab clears the list;
         the clean-up never drops the newest product; a deletion in another tab doesn't wipe a memory-only list).
   iv.   Tested: browser checks 30/30 (this round) + 20/20 + 12/12, e2e API 114/114 and browser 38/38.


30. 29 Oct 2026 (PR #9 review, Nishita)

   i.    Vineet's review of PR #9: 7 points, all real, all fixed. Private window now personalises for the visit
         (history kept in memory per key when storage is blocked or full); one shared hook `useHistory` for the
         enquiry list and the recommendations, live across tabs; one shared `HomeProductCard`.
   ii.   Independent review of those fixes: 8 more, all fixed. Rules kept: the enquiry list is cleaned only
         once per page load, and a toggle or a send only changes the products it is about (a product another
         tab added, even one this page doesn't know, is never deleted; since the fourth review: kept, but the
         saved list is capped at the newest 20). Recommended never reshuffles on screen.
   iii.  Nishita's `.env` points to the Singapore database (checked 29 Oct).
   iv.   Tested: logic 6/6, browser checks 12/12 (review fixes) + 20/20, e2e API 114/114 and browser 38/38.


31. 29 Oct 2026 (recommendations + pop-in cards, Nishita, branch kjs_n2)

   i.    "Recommended" section on the home page. Personal picks come from what the visitor opened (product page,
         quick view) or put in their enquiry list, kept in THEIR browser only (localStorage `kjs_viewed`,
         `kjs_enquiry_list`; `lib/history.ts`). Nothing is sent to us. First-time visitors: a mix across
         categories, server-rendered (public pages stay server-rendered). Always 8 cards (no layout shift);
         changes are applied only while the section is off screen.
   ii.   `Reveal` repeat mode: product cards and category tiles pop in every time they come into view, down or
         up; the ripple follows the real column; everything shows when printing.
   iii.  Backlog R29 fixed: after sending, the enquiry list is emptied on screen and in storage together.
   iv.   Two independent code reviews (20 findings, overlapping), fixed. Pulled Vineet's work (PR #6 merged,
         Claude review workflows, Singapore database) into kjs_n2 first: no conflicts.
   v.    Still to decide (R31–R33): deals strip, best sellers, frequently searched (no made-up claims).


32. 28 Oct 2026 (PR #6 merged, database moved to Singapore, Vineet)

   i.    New Neon project in Singapore (aws-ap-southeast-1). Migrations to 0011, `app.seed`, `app.seed_catalogue`
         (58 products). v1 and v2 `.env` both point to it; old US lines kept as comments. The URL must stay
         `postgresql+asyncpg://...?ssl=require` (asyncpg doesn't take `sslmode` / `channel_binding`).
   ii.   Measured from this PC: one database trip 70–180 ms (was about 560 ms). `/auth/me` still 0.5–0.7 s (R30).
   iii.  PR #6 reviewed four times, approved and merged. Follow-ups R25–R29.
   iv.   The Singapore password was pasted in chat: reset it (B9). Nishita switches her `.env` once she has it;
         she doesn't need to seed (the data is in the shared database). Done: her `.env` points to Singapore.
   v.    Neon agent skills installed locally (`.claude/skills/neon*`, `skills-lock.json`), gitignored. The app
         still uses only the connection string (decision 13).


33. 28 Oct 2026 (PR #6 third review, Nishita)

   i.    e2e `browser_e2e.mjs` expected the old home text ("Explore products"): now "Explore the range".
   ii.   Home texts come from the backend defaults (`content_service.TEXTS`), which always win over a frontend
         fallback: new chocolate / wafers / biscuits wording for home.hero_text and seo.home.*. None were
         customised in Admin > Website, checked in Neon.
   iii.  Pacho Fret 663 and 664 are both cocoa in the printed catalogue (page 30), in two pack designs: labelled
         "red pack" and "brown pack" in the seed, and in Neon with a one-off update (only if unedited).
   iv.   Follow-ups R21–R24 added; R20 closed (the API already checks image_path).


34. 28 Oct 2026 (PR #6 second review, Nishita)

   i.    4 blockers fixed: category panel gap (padding, not margin), search results stay open while focus is in
         the search box (no timer), one progress bar inside the header (CSS: <html data-navigating> or a
         loading screen on the page), bar only for real page changes.
   ii.   Reviewer's fix for the bar (bubble phase) would never start it: Next's <Link> always calls
         preventDefault() (link.js, linkClicked). Kept capture phase + data-no-progress opt-out.
   iii.  CI runs `next typegen` before `tsc` (next-env.d.ts is gitignored). Proven with a test image import.
   iv.   Found while testing: home page scrolled sideways on phones (certification logos); fresh home load
         showed no bar. Both fixed. Independent review of the final code: 5 more fixed, 3 explained.
   v.    Tested: real mouse and keyboard in Chrome, 390 px frame, ticker simulated. NOT tested: a real phone,
         Safari, Firefox. Follow-ups R17–R20 in backlog.


35. 28 Oct 2026 (PR #6 review fixes, Nishita)

   i.    Vineet's review of PR #6: 4 blocking + 6 follow-ups, all fixed. Enquiry form now opens in a portal
         (a CSS transform on the bar squeezed it), stale saved products dropped, list emptied after sending,
         Clear on phones, message box limited to what fits in 4000 characters.
   ii.   Follow-ups: product meta description = summary only, search matches item numbers and word starts
         (not "24 pieces"), Popular uses best sellers, admin headline is the h1 on slide 1, hidden slides inert,
         category panel closes on blur/Escape, product list sent to the browser once (context), imageOf in ProductCard.
   iii.  Tested in Chrome against a throwaway database (not Neon): all 4 blocking fixes checked.
   iv.   Catalogue seeded into Neon (58 products). `frontend/next-env.d.ts` no longer tracked (gitignored).
   v.    Home page: overlap fixed, Next.js dev badge off, loading screen (home only), gold progress bar on page
         changes, scroll animations (`components/public/Reveal.tsx`, one shared observer).
   vi.   Independent code review: 10 findings, all fixed. Worst: a loading.tsx over product/category pages made
         missing pages answer 200 instead of 404. Rule: no loading.tsx above pages that call notFound().


36. 27 Oct 2026 (catalogue + marketplace home page, Nishita)

   i.    Read the 50-page catalogue PDF (pictures only, no text): 58 product families, 156 items.
   ii.   New `backend/app/seed_catalogue.py`: 4 new categories (old ones kept) and 58 products. Only file
         added in the backend (Vineet works on the backend in parallel).
   iii.  58 product pictures cut out of the PDF with a script, cleaned, same background: `frontend/public/images/products/`.
   iv.   New home page: search with instant results (also by item number), category menu with product panel,
         banner slideshow, buyer panel, category tiles, product tabs, quick view, enquiry list (up to 20 products,
         one enquiry), "how it works". New: `components/public/home/*`, `lib/catalogue.ts`. tsc passes.
   v.    Smart App Control blocks Python on Nishita's PC (also uv's Python). Backend runs in Docker there.
   vi.   The home page shows a 500 error when the API is off (by design in `serverGet`). Start the backend first.
   vii.  New assumptions A73–A77, inputs I13, I14 (phone number mismatch).


37. 27 Oct 2026 (production-readiness review)

   i.    `docs/` is now committed (shared with the teammate). `.env` stays private: each person makes their
         own from `.env.example`.
   ii.   Three independent reviews of the backend: server behaviour, data correctness, security.
         Security: no blockers. Everything found was checked against the code before fixing.
   iii.  Must fix (done): nginx kept old container addresses after a deploy; approving a missed punch erased
         the real check-out; one config typo could silently stop all background jobs.
   iv.   Should fix (done): re-enabling accounts, admin lock-out by strangers, unverified mail-server TLS,
         slow mail server stalling jobs, customer data in error logs, random 502s, limiter memory,
         long names breaking actions, board time a day early, finished boards/batches, lead status rules,
         silent import cut at 5000 rows. Plus about 20 smaller ones (backlog section 9).
   v.    New rules to review: A67–A72. Migration 0011. 22 new tests (162 backend tests in total, all passing),
         114 API + 38 Chrome end-to-end checks pass. nginx container swap tested for real.
   vi.   e2e backend now runs with background jobs off (the minute job raced the "preview" check).
   vii.  Merged into `main` with pull request #5 (CI green). Needs `alembic upgrade head` (migration 0011).


38. 26 Oct 2026 (merge, speed, Smart App Control)

   i.    Review fixes committed (`ba19e69`) and merged into `main` with `ebfe12a` (pull request #3).
   ii.   Slow admin, portal and Koko: measured. Neon (US) is about 560 ms per query from India, 1.8 s to connect.
         Pages make 3 to 6 queries, so 2 to 3 s per click. Fix for dev: local Docker database (`docker compose up -d db`).
         Production is fine: Postgres sits next to the app on the server.
   iii.  Koko model `openai/gpt-oss-120b` is a thinking model (hidden reasoning tokens). Faster model to be compared.
   iv.   Smart App Control turned off by Vineet. B12 closed; `.venv` Python works again.
   v.    Next.js 14 → 16.4.3, React 19, next-intl 4 on branch `next16` (B13 closed). 14 unused packages removed.
         All checks pass: tsc, build, dev, 114 API + 38 Chrome e2e, Docker image. Merged: PR #4 (27 Oct).
   vi.   Senior review of the upgrade: fetch cache still works (0 API calls on 5 loads), CSP clean in Chrome,
         visuals same. Found: image paths with `?` break in Next 16, outside URLs crash the page. Fixed (A66),
         139 backend tests pass.
   vii.  next-intl kept although unused today (B16): ready for Stage 2 languages.


39. 25 Oct 2026 (senior review)

   i.    Four independent reviews: login and access, untrusted input and files, backend logic, frontend and server.
         About 50 findings; every high and medium one fixed and tested. Not committed yet (Vineet decides).
   ii.   Worst ones fixed:
         a.  An offer link could be `javascript:` and run code as an admin who clicked it.
         b.  Anyone with `staff.approve` could give themselves every permission or disable the admins.
         c.  After 10 wrong passwords the right one still worked, so guessing never stopped.
         d.  Board members could make order documents public on the internet.
         e.  A line break in a visitor's name stopped all emails and re-sent others every minute.
         f.  An Excel "zip bomb" could freeze the API. Koko had no total cost cap.
         g.  Double clicks could double-assign batches, double-claim leads, or duplicate board tasks.
         h.  Production: the app used the database owner; backups readable by all; restore could half-fail.
   iii.  Package security updates: FastAPI 0.129.2 (Starlette 0.52.1), python-multipart 0.0.32, Node 22, nginx 1.28,
         cloudflared 2026.9. Next.js 14.2.35 was already up to date.
   iv.   Migration 0010 (email retries, one open batch per person, indexes): applied to Neon and the test DB.
   v.    Tests: 138 backend tests pass (13 new). Production stack re-tested on this PC: limited DB user verified,
         CSP gives no browser errors, login redirect can't leave our site, restore drill passed.
   vi.   Left for later on purpose: `backlog.md` section 8 (R1–R12). New decisions D20, D21; blockers B13, B14;
         assumptions A59–A65.


40. 25 Oct 2026

   i.    Merged Phase 1 into `main` (pull request #2, CI green).
   ii.   Production setup in `deploy/`: Docker images (non-root), production compose (Postgres 17, nginx,
         Cloudflare Tunnel), deploy / backup / restore scripts, deploy guide.
   iii.  The API now refuses to start in production with unsafe settings.
   iv.   Tested the whole production stack on this PC: pages through nginx, fake IP can't dodge the rate limit,
         30 MB upload rejected, backup → damage → restore brings everything back. 125 backend tests.
   v.    Fixed the old nginx config (it cut `/api` off every address). Dev `docker-compose.yml` now only has the databases.
   vi.   Pushed `ebfe12a` to `kjs_v`, not merged yet.
   vii.  Windows Smart App Control started blocking `.venv\Scripts\python.exe` (B12). Workaround in the backlog.
   viii. New guesses A53–A58 in `backlog.md` section 3.


41. 24 Oct 2026 (morning)

   i.    Committed and pushed all Phase 1 work to `kjs_v` (`3a88c65`).
   ii.   Docs cleaned up: tables replaced with numbered lists; new `kb.md` (look up any word);
         removed old files (status-for-replanning, motivation, requirements-review, video summary, old learning notes).
   iii.  Next: production setup.


41. 23–24 Oct 2026 (night)

   i.    New plan from `master-build-prompt.pdf`: Phase 1 in 2 weeks, one list (`checklist.md`).
   ii.   Built every Phase 1 feature: settings files with live reload, JSON logs with request IDs, background jobs,
         attendance, lead SLA timers, notifications, tasks, file storage, order boards, approvals, auto-assign,
         gated forms, offers ticker, WhatsApp button, partners page, private-label builder, and all admin pages.
   iii.  Migrations 0003 to 0009 applied to Neon and the test database.
   iv.   End-to-end testing found and fixed 2 real bugs:
         a.  Every visitor looked like the same IP behind the Next.js proxy, so they shared one rate limit.
         b.  The first request after Neon dropped its connections failed (`pool_pre_ping` back on).
   v.    Every guess written in `backlog.md` section 3 (A1–A52).


43. 23 Oct 2026 (5)

   i.    Holidays table and calendar API, SEO (sitemap, robots, JSON-LD), CI workflow, Koko rules hardened. 52 tests.


44. 23 Oct 2026 (4)

   i.    First working slice: website, Koko on Groq, login, leads, admin.


45. 23 Oct 2026 (2 and 3)

   i.    Installed Docker and gh, cloned the repo, decided D1–D8, made `trackEXP.md`, summarised the demo video.


46. 23 Oct 2026 (1)

   i.    Read all the planning documents, listed the conflicts, set up `docs/`.
