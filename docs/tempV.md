# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).


## Monitoring link, Phase 1: attendance feed (28 Nov, branch `feat/monitoring-link-feed`)

1. What: the feed the laptop-monitoring server polls (its CRM side is `monitering/docs/ARCHITECTURE.md` 7.3).
   `GET /api/v1/integrations/monitoring/api/employees`, `.../api/attendance/changes?since=`,
   `.../api/attendance/events?employee_id=&from=&to=`. Login is `X-Api-Key` (`MONITORING_FEED_KEY` in .env).
   Plan: `INTEGRATION_PLAN.md` v2 (next to both repos).

2. Why a new table (`attendance_events`, migration 0037) instead of reading the punches:
   i.    the monitoring server applies each event id once and never edits history, so the feed must only ever
         say in, out, in, out per person;
   ii.   a regularization edits punch times in place: from the punches it would look like a new check-in in
         the past (a ghost session: tracked while off duty).

3. Rules (`services/monitoring_link_service.py`):
   i.    check-in / check-out write an event in the same transaction as the punch;
   ii.   forgotten check-out: job `monitoring_auto_out` (any time) closes it at shift end + grace
         (`monitoring_link.ini`), max `max_shift_hours`, and tells the person. CRM attendance is NOT changed;
   iii.  a check-in while the feed is still open closes the old one first;
   iv.   a regularization only sends "close a day still open here". Moved times are not sent (known limit:
         monitoring reports keep the real punch times for that day).

4. Decisions: module `monitoring` (default off, needs attendance at least as far). Feed key check does the
   area check itself (`core/service_key.py`): `require_module` needs a logged-in person. nginx refuses
   `/api/v1/integrations/` from outside (a test checks the block). `pending`/`rejected` users are not listed:
   monitoring revokes the laptops of anyone `inactive` for good.

5. Not run yet: the DB tests (`tests/test_monitoring_link.py`). This PC had no Docker and only Python 3.13.
   Checked without a DB: imports, route-area test, nginx test, module rule, auto-out times, key + 422 checks
   over HTTP. Run `pytest tests/test_monitoring_link.py tests/test_attendance.py tests/test_modules.py` first.
   Code review (28 Nov) fixed: test_all_on_by_default, paging overlap, purge while off (own job), night shift
   after midnight, auto_out one commit per person + clock_timestamp(), employee_id check, key helper name,
   one file name (monitoring_link).

6. After merging: `alembic upgrade head` (0037). Next: Phase 2 (local contract test against the monitoring
   backend with `CRM_MODE=api`).

7. kb.md terms: attendance feed, auto-out, service key.

## Monitoring link: integration review fixes + instant push (28 Nov, same branch)

1. Integration review (both repos) found 8 issues; all fixed:
   i.    monitoring lost a new person's first check-in (event stored before the employee check) -> monitering
         branch `feat/crm-push`: unknown person = not stored, employees synced first;
   ii.   "disabled" revoked laptops for good -> we send `disabled` as it is; monitoring revokes only `exited`;
   iii.  overtime check-in closed after 60 min -> `overtime_auto_out_hours = 4`; grace now at least 15 min;
   iv.   lock check after a 35-day leave got 422 -> the range is shortened to its last 31 days;
   v.    no route between the servers -> shared Docker network `kjs_mon` (`deploy/docker-compose.monitoring.yml`,
         monitoring's compose); monitoring's nginx now closes `/api/crm/*` from outside except `/sso`;
   vi.   people at work missed if monitoring started late -> every poll also lists open check-ins (own ids);
   vii.  check-in closing a forgotten session used +16 h -> same time as the auto-out job;
   viii. cursor mixed app and DB clocks -> "now" is the DB's `clock_timestamp()`.

2. Push (Vineet: "no delay"): after any commit that wrote attendance_events or changed a person's
   name/email/branch/reporting_to/status, an SQLAlchemy `after_commit` listener starts a push
   (POST mon-api:8000/api/crm/attendance/push, /employees/push). Each push carries the person's recent events
   in order, read after the commit, so pushes arriving in any order end the same. A failed push never fails the
   punch; the 30 s poll delivers it. `.env`: MONITORING_BASE_URL, MONITORING_API_KEY. Not literally zero:
   one hop on the same VPS is a few ms; the laptop then hears it over its WebSocket.

3. Checked here: monitoring suite 47 passed (8 new push/fix tests); cross-app contract test (our payloads
   through monitoring's real endpoints) passed; DB-free checks of the CRM side passed; compose files parse.
   NOT run here: the CRM DB tests (no Postgres on this PC) -> run tests/test_monitoring_link.py first.


## Monitoring Phase 3: pages, approvals, bell, live (28 Nov, branch `feat/monitoring-pages`, stacked on #147)

1. Pages: `/admin/monitoring` (unlock requests with Approve/Reject, live status, open alerts) and
   `/employee/monitoring` "My activity" (own day). Sidebar: "Laptop monitoring" needs monitoring.view or
   monitoring.approve; "My activity" is for everyone (area `monitoring`).
2. Who sees whom (`services/monitoring_service.py`): admins everyone; others only people with
   `reporting_to == me`. Unlock decisions: checked here (my team) AND on the monitoring server; X-Actor is always
   the logged-in person. Every decision is in the audit log. The API key never reaches a browser.
3. No delay: the monitoring server pushes alerts, laptop states and unlock requests the moment they change
   (`POST .../integrations/monitoring/api/monitoring/push`, same key as the feed). We ring the bell
   (lock.requested -> the person's manager if they can approve, else every approver; lock.escalated and
   agent.tampered -> every approver; offline / sync alerts: page only) and tell open tabs over a live stream
   (`GET /api/v1/monitoring/stream`, Server-Sent Events; nginx passes it unbuffered). The tab reloads only what
   changed; the bell asks /employee/updates at once (MonitorBell).
4. Safety nets: job `monitoring_alerts_catchup` (rings an alert a lost push missed; `monitoring_alerts_seen`,
   migration 0038, keeps it to one bell) and pages reload every `page_refresh_seconds` anyway.
5. The stream uses its own short DB session (a route dependency would hold a pool connection for 30 min).
   It ends after 30 min and the browser reconnects (re-checks the login).
6. Monitoring repo: branch `feat/crm-live-push` (stacked on its #1): `app/services/crm_push.py`.
7. Local note: an unpinned FastAPI (0.165) registers included routers lazily, so the route-area test found
   no routes and passed vacuously on this PC; with the pinned 0.129.2 it checks all 187 routes (passes).

## Monitoring link: review of #147 fixed (30 Nov, same branch)

1. Fixed: old open check-ins are closed however old (the feed still lists only those under 17 h as "at work
   now"); off-shift early check-ins get `overtime_auto_out_hours`; the auto-out notice goes only to people who can
   see monitoring and not for old days (`auto_out_notify_hours`); `deploy.sh` adds the monitoring file when the
   `kjs_mon` network exists; extreme dates no longer give a 500.
2. Found while fixing: a push that closed an old check-in sent only the new check-in, which monitoring would
   ignore. A push now also carries events just written.
3. "The feed can drop events": not so, a test delivers all 150 of a 150-row burst with a page of 100.
4. Known limit: someone who checks in over 4 h before the shift and stays is not tracked after those 4 h.
5. Tests: backend 900 pass (this time with Postgres).
## 30 Nov: host nginx (branch chore/host-nginx)

1. Done on the server: `server_tokens off;` in `/etc/nginx/nginx.conf`. Checked from outside: `Server: nginx`, no
   version in the headers or error pages (ZAP SEC-04).

2. Already there: `X-Forwarded-For $remote_addr` and `X-Forwarded-Proto $scheme`, so R121.i needs no server change.
   `$remote_addr` replaces what a visitor sends; `$proxy_add_x_forwarded_for` would add to it.

3. The config is now in `deploy/host-nginx/`, and `deploy/README.md` section 1 is updated (R118.iii).

4. For the backlog (host nginx, not changed here):

   i.    `proxy_read_timeout 60s`, but the Docker nginx allows Excel and lead-file imports 120 s: one the API takes over a
         minute to answer fails at the host nginx first.
   ii.   No `Upgrade` / `Connection` headers for WebSockets: add them before chat is switched on.
   iii.  HSTS, COOP and CORP are in `nginx/security-headers.conf` but missing on live (checked 30 Nov). Guess: the
         Docker nginx still has the old file. Recreate that container after the deploy and check again.

5. Still to check: real visitor IPs in the Docker nginx log.

## 30 Nov: Cloudflare and the visitor's IP (branch docs/cloudflare-real-ip)

1. Review of #153: `deploy/README.md` 1.iv only mentioned the Docker nginx. New 1.v: the host nginx needs
   `set_real_ip_from` (Cloudflare's ranges) and `real_ip_header CF-Connecting-IP`.

2. 1.iv said to remove the `CF-Connecting-IP ""` line in `nginx/default.conf`. Not needed: the IP arrives in
   `X-Forwarded-For`. Docs only, nothing changed or tested on the server.

## 30 Nov: breaks are saved (branch feat/breaks-save)

1. New table `breaks` (migration 0039), `services/break_service.py`, `POST /attendance/break/start` and `/end`.

2. Switch `breaks` in modules.ini (off for now): off stops STARTING a break only. Ending always works.

3. Check-out ends a break. The next check-in closes one left open, at the auto check-out time of its check-in.

4. Work hours do not change. Nothing is sent to monitoring yet (next PR): keep `breaks = off` until that one is merged.

5. Guess for backlog section 3: a break is shown, not deducted from work hours (Vineet to confirm with KJS).

## 30 Nov: breaks pause the laptop (branch feat/breaks-monitoring)

1. The feed sends `break_start` and `break_end`. A session is open until its `punch_out`, whatever the last event is.

2. Auto check-out works from the session check-in, also closes sessions whose last event is a break, and ends the break.

3. Lock order everywhere: attendance row, then break, then the per-person event lock.

4. Auto check-out needs the jobs on (`KJS__APP__JOBS_ENABLED`): turn them on before monitoring is used.

5. Monitoring repo: no change needed (checked with its real code, 7 cases).

## 30 Nov: break page and reminders (branch feat/breaks-page)

1. Break / End break button (only when the server says breaks are on for that person), "On a break" on the Today card.

2. Break minutes in week, month and the export (last column). Hours unchanged.

3. Job `break_reminders`: the person at 60 min, the manager at 90 (admins if none), once per break. Migration 0040.

## 30 Nov: rolling back breaks (branch feat/breaks-rollback)

1. `python -m app.rollback_breaks` (steps at the top of the file), before deploying code older than the breaks PRs.

2. Rehearsed with the code on main: without it a session after a break is never closed, with it auto check-out closes it.

## 30 Nov: a fixed config file is no longer marked as refused (branch fix/config-refused-flag)

1. `_validate` never cleared `REFUSED` when every file was fine, so the Settings page kept saying a fixed file was refused.

2. Also why `test_rollback_breaks.py` failed (12 tests) right after `test_modules.py`.

## 30 Nov: breaks switched on (branch config/breaks-on)

1. `breaks = on` in modules.ini. The breaks PRs (#157, #159, #160, #163) are all on main.

2. Reminders and auto check-out need the jobs on (`KJS__APP__JOBS_ENABLED=true`).

## 30 Nov: tests never use the real monitoring server (branch test/no-real-monitoring)

1. `conftest.py` blanks the three MONITORING settings: with a filled-in `.env`, tests pushed fake attendance to that address.

2. Such a push, cut off when its test ended, is the likely cause of a hung local run. CI has no `.env`, so it never hung.

For backlog.md (Employee Monitoring screens 2 to 4):

R132. Employee Monitoring screens 2 to 4, left for later (1 Dec)  🟢
   i.    Monitoring server: a laptop that uploads more than a day late is missing from the saved daily numbers, so from
         Reports, until someone opens that day while it is still "yesterday".
   ii.   Monitoring server: rebuilding a day older than `screenshots_days` sets its saved `screenshot_count` to 0.
   iii.  Monitoring server: removing a laptop in its own dashboard (not in the CRM) leaves its unlock request waiting.
   iv.   Agent: a locked laptop that is OFFLINE while it is removed keeps its lock screen (its token is refused, so it never
         hears). `SetRevoked` in AgentRuntime.cs should drop the lock. Until then: approve or remove while it is online.
   v.    Team today counts finished tasks with leads.view_all; One employee lists them only with tasks.assign.


## Confirmations go away, and the admin bell (1 Dec, branch `feat/admin-bell`)

1. Confirmations (`components/portal/Msg.tsx`, login, client schedulers) go after `confirm_seconds`; errors stay. `keep` on
   `Msg` = a result to read (imports, auto-assign).

2. Bell: requests (sign-up, leave, missed punch, problem report) ring whoever may decide; `notification_service.settle`
   clears them when decided. A new request kind: put its id in the link, so settling one never clears another.

3. Copies for admins: `notification_service.copy_to_admins` (column `team_copy`, migration 0041). A new `notify()` about an
   employee's work needs its own copy line; never for chats.

4. For the backlog:
   i.    The Approvals red number does not count leave requests.
   ii.   Laptop offline is not in the bell: the monitoring server leaves that alert open when the person checks out while
         offline. Fix it there first.
   iii.  Copies are one row per admin. With 20+ admins, one shared row per event would be better.
   iv.   A file delete request stays in the other approvers' bells after it is decided (as before): put the file's id in its
         link and settle it in `decide_delete`.
   v.    `DELETE_BATCH` and the reading speed in `lib/brief.ts` are constants, not in an ini.
   vi.   Config loader freeze (old; `core/config/ini.py`, `_Store.load`): a wrong value logs `config.invalid` while the lock is
         held; the log line calls `cfg()` (`core/logs.py` `mask`), and when the files were last checked over
         CHECK_EVERY_SECONDS ago that waits for the same lock for ever. Needs a wrong value AND a forced reload (admin's
         Reload button), so rare, but the whole API stops until a restart. Also hangs test runs (`test_config.py`). Fix: an
         RLock, and set `checked_at` when a load starts; a test that freezes on the old code.
   vii.  An idle lock (monitoring #8) still reads "closed N min" in the CRM's unlock request.


## Open apps and tabs, screenshots per monitor (1 Dec, branch `feat/monitoring-open-items`)

1. Employee Monitoring > One employee: "Open apps and tabs" (admins only, loaded on demand, each look in the activity log).
   Needs the monitoring server of kjs-monitoring-ext #12; an older one answers "no list of open apps yet".

2. Screenshots say which screen they show (monitoring #13). A new alert, `extension.silent`, rings the bell like
   `agent.tampered`; `browser.other` shows on the page only.

3. Guess, for backlog.md section 3: open apps follow the screenshot rules (admins only, the monitoring module switch, no
   permission of their own), because titles can be private.

4. New terms for `kb.md`: open item (something open on a laptop, used or not), per-monitor screenshot.


## Frontend restructure R1: shared and shells (2 Dec, branch `refactor/fe-shared-shells`)

Plan: `uiRestructUpdate.md` (Part 1, step R1). Move-only: no logic or look changes.

1. Layers, one way only: `app` → `shells` → `features` → `shared`. The frames (`shells`) show feature parts such as
   the bells; features never import a frame; `shared` imports nothing above it.

2. What moved (`git mv`, every import rewritten by a script):
   i.    `frontend/src/shared/ui/`: LoadError, Loading, Spinner, Toast, StatTile, charts, icons, FilePreview, Reveal,
         ErrorPanel, and the portal's UI kit used by many features: ui, Msg, DataTable, FileList; NavigationProgress
         (a feature starts its bar).
   ii.   `frontend/src/shared/lib/`: api, logger, safe-url, history, server-wake, preview, firebase, modules,
         portal-session, assets, people, brief, site (company facts, used by many website parts).
   iii.  `frontend/src/shells/site/`: SiteHeader, SiteFooter, MobileNav, ThemeToggle, ProgressBar, JsonLd, theme.
   iv.   `frontend/src/shells/portal/`: PortalShell, SidebarNav, AccountMenu, Bell, nav-order.

3. One small code change: `useMe()` (who is signed in) moved from `PortalShell.tsx` to `shared/lib/me.ts`. The frame
   still provides it (`MeContext.Provider`); 20 files import it from the new place. Same context object, same behaviour.

4. Two things that would have broken silently, both fixed:
   i.    Tailwind only makes the classes it finds in its `content` folders. `tailwind.config.ts` now also scans
         `src/features`, `src/shells` and `src/shared`. Checked: main and this branch give the same 1140 CSS rules.
   ii.   `tests/lib.test.mjs` read `src/lib/<name>.ts`. It now finds a helper by file name anywhere under `src/`, or by
         path when two files share a name (`load('shared/lib/api')`; each feature gets its own `api.ts` in R2).
         Checked with a second `api.ts` (tests pass) and a second `modules.ts` (a clear "give the path" error).

5. `api.ts` moves whole. It is split into the features one by one in R2 (each feature takes its own types and calls).

6. Known backwards imports, fixed when those features move in R2:
   `shared/lib/api.ts` → `lib/insights`, `shared/lib/history.ts` → `lib/catalogue`, `shared/lib/portal-session.ts` → `lib/updates`.

7. Ran: `npx next typegen` + `npx tsc --noEmit` (0 errors), `npm test` (126 pass), `npm run build` (passes),
   Tailwind output compared with main (same). Not run: clicking through in a browser (the build compiles every page).

8. Code review: pass 1 found no bugs, 2 minor points, both fixed (test lookup by path; `shared` importing the frame).
   Pass 2: `backend/tests/test_monitoring_pages.py` reads `SidebarNav.tsx` by its path (backend CI would fail): fixed,
   and every R step now checks that the frontend paths written in backend tests, scripts and deploy files still exist.
   `SRC_DIR` (tests on an older `src/`) works again: a path that isn't there falls back to the file name.
   Ran the whole backend suite: 1244 pass.
   Pass 3: no bugs. Left for later (cosmetic): the header comment of `tests/lib.test.mjs` names only
   src/shared, src/shells and src/features, but the lookup searches all of `src/` (also `src/lib` until R2 ends);
   a doubled blank line in `PortalShell.tsx` where `useMe` was. Both go away naturally in R2/R3.

9. For the docs fold after merge: old paths in `kb.md`, `memory.md`, `backlog.md`, `codeReview.md` and
   `docs/prompt.md` (section 3, item iii) point to `frontend/src/lib/...` and `components/...`. Update them then.


## Frontend restructure R2a: website catalogue side (3 Dec, branch `refactor/fe-website-catalogue`, stacked on R1)

Plan: `uiRestructUpdate.md` (Part 1, R2). Move-only, one commit per feature group.

1. New feature folders, each with `index.ts` (its front door; files outside the folder import from it):
   i.    `features/catalogue`: product cards, lists and menus, CatalogueContext, catalogue helpers, this browser's
         product history (`history.ts`, was in shared), and the Category/Product/AdminCategory/PublicFile types (out of api.ts).
   ii.   `features/enquiry`: EnquiryButton, EnquiryForm, GatedActions. (CountryPicker, countries and countries-data went
         to `shared/` in review pass 1: see 5.iii.)
   iii.  `features/private-label`: Configurator.
   iv.   `features/partners`: PartnerForm, PartnerStrip, partner types, BrandPartner types and `brandPartners()`.
   v.    `features/contact`: WhatsAppButton.

2. Edge cases found and fixed:
   i.    `history.ts` uses a browser-only React hook. Server pages now reach it through the catalogue front door, so it
         got `'use client'` (the build refused it otherwise). Checked: no server file uses anything from it.
   ii.   `scripts/make_countries.py` wrote `countries-data.ts` to `src/lib/`; it would have recreated the old file.
         Now writes to `shared/lib/`.
   iii.  Comments in `catalog_service.py`, `test_seed_catalogue.py`, `test_content.py` point at the new frontend paths.

3. Ran: `tsc` (0 errors), `npm test` (126 pass), `npm run build` (passes), Tailwind vs main (same 1140 rules),
   `next start` with the local API: every public page and the login page answer 200, and a headless Chrome opens
   all 8 with the right heading and no JS error. Not run: staff portal pages in a browser (need a login); the build
   compiles them and no portal file moved in this step except imports.

4. Still backwards (fixed in R2b/R2d): `shared/lib/api.ts` → `lib/insights`, `shared/lib/portal-session.ts` → `lib/updates`.

5. Review pass 1 (no bugs; 3 points, all handled):
   i.    Bundle size. Measured the gzipped JS each page declares (prefetches for other pages not counted), main vs
         branch. Front doors made public pages 8-10 KB bigger (server pages import a front door and the bundler kept
         its unused browser parts). Fix: `"sideEffects": ["*.css"]` in `frontend/package.json` (only CSS is
         imported for its side effects; not a dependency change). Now every page is the same size as main
         (e.g. `/` 227 KB, `/products` 217 KB, login 236 KB) and the CSS is the same (95,876 bytes).
   ii.   Rule 2 refined (plan): outside a feature, import its front door or a file the front door re-exports;
         browser files import the exact public file (8 files changed).
   iii.  CountryPicker + countries + countries-data moved to `shared/`: used by 5 features (enquiry, partners, users,
         Koko, sign-in). `make_countries.py` writes there.
   iv.   `history.ts`: kept `'use client'` (one store with a React hook; splitting it would change logic). The
         catalogue front door exports only `rememberViewed` from it, so server code can't call the rest by mistake.
   v.    Comments that named moved files point at the new paths (8 files).
   vi.   Pass 2: rule written down in `frontend/CLAUDE.md` (item 6): no import of an app file only for its side
         effects, because `sideEffects` lets the bundler drop it. Checked: none today.
   vii.  Pass 3: no bugs. Two leftovers, both done in R2b: the catalogue front door re-exported `rememberViewed`
         though nobody used it through there; pages imported one front door on several lines (merged into one). Not changed:
         `backend/alembic/versions/0036_product_items.py` (an applied migration is never edited, even a comment).


## Frontend restructure R2b: website content (3 Dec, branch `refactor/fe-website-content`, stacked on R2a)

1. New feature folders (each with `index.ts`):
   i.    `features/website-content`: HeroCarousel, CountUp, StepsLightUp, OffersTicker, SiteTopStrip, ConnectPopup,
         HoverGrowSides, OfferDock, TalkBubble, useTalkPage, talk helpers; Offer / ActivityLine / hero types and
         `publicHero()` (out of api.ts).
   ii.   `features/website-admin`: HeroAdmin, ShowcaseAdmin; the Admin > Website types (out of api.ts).
   iii.  `features/site-insights`: SiteTracker, TrackView, WebsiteInsights (report), `insightsConfig()`. (The tracker,
         `insights.ts`, went to `shared/lib/` in review pass 1: see 5.i.)
   iv.   `features/koko`: KokoChatWidget and its reply types.

2. `InsightsConfig` (the tracker settings type) moved into `shared/lib/api.ts` next to `PublicConfig`, which carries
   it. `shared/lib/api.ts` no longer imports a feature. `insights.ts` re-exports the type, so nothing else changed.

3. Ran: `tsc` 0 errors, 126 tests, build, Tailwind same as main, headless Chrome on 8 public pages + login (no JS
   errors), JS per page = main within 1 KB (`/` 227, `/products` 217, login 236). Not run: Admin > Website and
   Reports > Website insights in a browser (need a login); the build compiles them.

4. Still backwards (fixed in R2d): `shared/lib/portal-session.ts` → `lib/updates`.

5. Review pass 1 (no runtime bugs; rule points, all fixed):
   i.    Loop catalogue → site-insights → catalogue, and the tracker (`insights.ts`) used by 4 features: the tracker
         moved to `shared/lib/insights.ts`. site-insights keeps SiteTracker, TrackView, WebsiteInsights, `insightsConfig()`.
   ii.   Front doors re-exported browser-only helpers (`draftFor`, `somethingOpen`...). Every front door is now
         generated the same way: a server file is fully exported; a browser file only its component, its types, and
         the named values outside server code uses (e.g. `CatalogueProvider`). So server code can't reach a
         browser-only helper by mistake. Browser files import the exact file, also for types (HeroAdmin).
   iii.  Repeated imports of one front door merged into one line (6 pages). Stale comment in history.ts fixed.
   iv.   New check in every step: no value-import loop between features, no import of a feature's private file.
   Pass 2 (no runtime bugs; 4 rule points, fixed): a front door now lists every name used from outside the feature,
   by server or browser code (was server only: Admin > Website's `ActivityAdmin`/`PartnerLogosAdmin` and TrackView's
   `rememberViewed` were private); the check now compares names, across all of `src/`. Files import their own
   feature by relative path (13 files). Tracker comments point at `shared/lib/insights.ts`.


## Frontend restructure R2c: sales and people (3 Dec, branch `refactor/fe-sales-people`, stacked on R2b)

1. New feature folders (each with `index.ts`):
   i.    `features/leads`: LeadsTable, ImportLeads, LeadSourceList, ExtraColumns; Lead/Contact/ContactDetail/LeadNote
         types and `leadPages()` (out of api.ts).
   ii.   `features/assign`: BuyerRecord/BatchInfo types (My batches = auto-assigned buyer records).
   iii.  `features/tasks`: Task/TaskStats types.
   iv.   `features/users`: UserCard, UserForm, PermissionsBox; StaffUser type.
   v.    `features/approvals`: ApproveCard.
   vi.   `shared/ui/PersonPicker.tsx`: used by users and monitoring.

2. File map corrected (plan section 8): PlanEditor edits an order board's plan → boards (R2d), not assign;
   My batches lists auto-assigned buyer records → assign, not boards.

3. Portal pages checked without a real login (a real login would send the test password to Firebase, the real
   project): headless Chrome with a dummy session cookie answers every browser `/api/v1/*` call itself (a made-up
   admin for `/auth/me`, empty lists for the rest). Same 34 staff pages on main and on this branch: the output is
   identical, line for line (the same errors from the fake empty data on both). So no moved file broke a page.

4. Ran: `tsc` 0 errors, 126 tests, build, Tailwind same as main, no feature loops or private imports (checked by
   a script outside the repo for now; step R3 adds it to the repo as `frontend/tests/boundaries.test.mjs`).

5. Review pass 1 (no bugs):
   i.    The shared header of api.ts ("Types mirror the FastAPI schemas...") had travelled into `features/leads/api.ts`
         with the first type moved: back in `shared/lib/api.ts`. The new small api files lost their extra blank lines
         and doubled section headings. (The move script now keeps only comments directly above a moved type.)
   ii.   For backlog.md (older than this PR): there are two different `StaffUser` types, one in
         `features/approvals/ApproveCard.tsx` (`role: string`, optional fields) and one in `features/users/api.ts`.
         Rename ApproveCard's to `PendingUser` or use the users one. Not changed here: a move-only PR.
   iii.  Pass 2 (no bugs). For backlog.md (older than this PR, moved unchanged): `leadPages()` in
         `features/leads/api.ts` crashes when asked for 0 pages (`all[all.length - 1]` is undefined). Fix: guard
         `pages >= 1`, or `all.at(-1)?.length ?? 0`, with a test that fails first.
   iv.   Pass 3 (no bugs). Left for R3 (the boundaries test): a front door lists every name used outside its feature,
         also plain helpers of browser files that browser code elsewhere uses (`pickExtra`, `useSourceLeads`,
         `usePhoto`...). A server file that called one would fail at runtime. R3's test should refuse a server file
         importing a non-component value from a 'use client' file through a front door. The two older points above
         (`StaffUser` twice, `leadPages(0)`) stay for backlog.md.


## Frontend restructure R2d: the rest of the portal (3 Dec, branch `refactor/fe-portal-rest`, stacked on R2c)

1. New feature folders (each with `index.ts`):
   i.    `features/attendance`: TodayCard; punch, week, month, regularization, holiday, shift and leave types.
   ii.   `features/breaks`: the break clock helpers.
   iii.  `features/boards`: BoardDetail, BoardHistory, PlanEditor; board types.
   iv.   `features/chat`: ChatList, MessagePane, NewChat, chat helpers.
   v.    `features/monitoring`: MonitorBell, TeamToday, OneEmployee, Laptops, OpenItems, Reports, their helpers
         (monitoring, monitoring-report, open-items, person, team).
   vi.   `features/notifications`: NoticePopups, ReportProblem, notice-popups; Notice type.
   vii.  `features/reports`: BusinessReport.
   viii. `shared/lib/updates.ts`: the portal's "anything new?" check (used by many features and the frame).

2. `src/lib/` and `src/components/` are now empty (gone). `shared/lib/api.ts` went from 398 lines to 227: it keeps
   only the API client and the shared types (Me, Colleague, PortalLimits, PublicConfig, SiteUi, texts, features).
   Nothing in `shared/` imports a feature any more (the last one, portal-session → updates, is fixed).

3. `backend/tests/test_monitoring_pages.py` reads the monitoring files by path: updated to `features/monitoring/`.

4. Ran: `tsc` 0 errors, 126 tests, build, Tailwind same as main, no feature loops or private imports; portal
   comparison (34 staff pages, dummy session, faked API answers) identical to main; public pages: no JS errors,
   JS per page exactly main's (`/` 227 KB, `/products` 217 KB, login 236 KB).

5. Review pass 1 (no bugs): one comment still named `components/portal/monitoring` (Admin > Monitoring page): fixed.
   Searched all of `frontend/src` and `frontend/tests`: no other mention of the old folders.
   Pass 2 (no bugs; 2 points, both done in R3): front doors list plain helpers of browser files (`minutes`,
   `chatUnreadChanged`...) that browser code elsewhere uses: R3's boundaries test refuses a server file taking one
   (rule 4); the dead `./src/components/**` line in `tailwind.config.ts` goes in R3.
   Pass 3 (no bugs). Left: rule 4 only looks one step deep. `features/monitoring/open-items.ts` has no 'use client' but
   calls `minutes` from the browser file `monitoring.ts`, so `groupItems` (exported through the front door) would
   fail on the server too. Nothing server-side uses it today. Options for later: mark `open-items.ts` 'use client', or
   move `minutes` (a pure formatter) into a file without 'use client'.


## Frontend restructure R3: the folder rules as a test (3 Dec, branch `chore/fe-boundaries`, stacked on R2d)

1. `frontend/tests/boundaries.test.mjs` (Node's runner, no package; `npm test` and CI run it). It reads every import
   under `src/` and checks: every feature has an `index.ts`; layers one way (app → shells → features → shared);
   outside a feature only its front door or public files and names; no loop between features (value imports);
   a server file can't take a browser file's plain value through a front door; browser files import exact files of
   other features (types excepted); a feature's own files by relative path; `src/lib` and `src/components` stay empty.

2. Proved it fails: on a copy of `src/` (SRC_DIR), one planted violation per rule. Each one made exactly its rule
   fail (the first try missed two: the parser ran on from code after an `export default function`; now an import
   clause may not contain `;` or quotes, and all 8 catch their violation).

3. `tailwind.config.ts`: the dead `./src/components/**` line removed (same 1140 CSS rules as main).
   `frontend/CLAUDE.md` item 2 names the new test.

4. Ran: `npm test` 134 pass (126 + 8), `tsc` 0 errors, build, Tailwind same as main.

5. Review pass 1: no product bugs, but holes in the test itself (fixed; a guard test with holes is a bug):
   capitalised constants (`MAX_EXTRA`, `PRINT`) passed as components; `export { a }` lists, `import * as`,
   side-effect `import 'x'` and dynamic `import('x')` were not seen; `'use client'` after a comment was missed;
   `export *` wrongly made a file's default public; the front-door reader only took one-line re-exports.
   The test now reads every import form and front doors with the same parser. Proved again on a copy of `src/`:
   16 planted violations (the 8 rules plus each hole), each caught by its own rule; a legal multi-line front door
   passes.

6. Review pass 2: more holes, all from reading imports with regular expressions (a comment with an apostrophe in a
   multi-line import hid it; an `export type X = {...}` line could swallow the next import; React contexts passed
   as components by name; re-exports through a second file and direct imports of a browser file weren't followed).
   Rebuilt on TypeScript's own parser (already a dev dependency, as in lib.test.mjs): imports, exports, comments,
   `type` markers and `default as` are read as the compiler reads them; a component is something declared as a
   function (not a capitalised name); re-export chains are followed to the real file; rule 4 also covers a server
   file importing another feature's browser file directly. Proved on 21 planted violations (each caught by its own
   rule) and 4 legal cases that must pass (multi-line front door, `default as`, a type-only re-export of a browser
   file with a namespace import, a CSS import in a front door): all pass. Known limit, documented in the test:
   browser vs server is decided by a file's own 'use client' line.

7. Review pass 3 (more patterns, none in the code today; all closed): a value imported then exported by a front door
   is followed to its real file; default exports are checked (a plain default value from a browser file is
   caught); destructured exports (`export const { a } = ...`); `export * as ns` makes the namespace public, not the
   file's names; a capitalised class that extends Component is a component; a `dynamic(() => import(...))` takes the
   default only, a side-effect import takes nothing; `.js`, `.jsx` and `.mjs` files are scanned too. Proved on 26
   planted violations (each caught by its own rule) and 6 legal cases (all pass).

8. Review pass 4 (6 points, all closed): a front door that imports then exports a name now makes that file public
   (it gave a false failure on legal code); a lowercase default function is a value, not a component; a dynamic
   import that isn't inside `dynamic()` / `lazy()` counts as taking the whole module; a type-only or `export * as`
   re-export makes nothing public; `import * as X` of a browser file is checked for `X.default`; `require()` and
   `import x = require()` count as imports. Proved on 31 planted violations and 7 legal cases.
   Stopping here: a checker of patterns can always be pushed one pattern further, and the codebase uses none of
   these. A later review's new edge cases go to backlog.md (with a planted case each) instead of more rounds.
## Frontend restructure R4: docs (3 Dec, branch `docs/fe-structure`, stacked on R3)

1. `docs/prompt.md` section 3, new-feature checklist: item iii points at `frontend/src/shared/lib/modules.ts`; new item
   viii says where a feature's frontend code goes and that `npm test` checks the folder rules.
2. Root `CLAUDE.md`: one line saying the frontend is organised by feature, pointing at `frontend/CLAUDE.md` item 6.
3. Not touched here (task-branch rule): `memory.md`, `kb.md`, `backlog.md`, `codeReview.md` still name old frontend
   paths (`frontend/src/lib/...`, `components/...`). They go in the docs fold after the R PRs merge, together with the
   backlog items noted in R1 to R3 (`StaffUser` twice, `leadPages(0)`, `open-items` on the server).

4. Review pass 1 (docs only; 3 points, fixed): `frontend/CLAUDE.md` item 6 lists the folder rules (it held only the
   layer order and pointed at `uiRestructUpdate.md`, which isn't in git). The checklist no longer reads as if one
   feature may never use another: through its front door is fine, without loops.
   Pass 2 (docs only; 5 points, fixed): item 6 now matches the test exactly: i to vii are checked (old folders
   added; type-only imports don't count for loops; components are fine on the server; `i18n/` and `proxy.ts` are
   outside the layers); viii (no side-effect-only imports) says it is not checked by the test.
   Pass 3 (docs only; fixed the important one and the rest, all small): the checklist now says a `'use client'` file
   imports the exact public file (it read as "always through the front door", against item 6 v); item 6 ii says
   `export *` never makes the default public; item 6 iv describes the parser-based component check; the 21 front
   doors and `tailwind.config.ts` point at `frontend/CLAUDE.md` item 6 instead of `uiRestructUpdate.md` (not in git);
   the empty, untracked `src/components/ui/` folder left on disk removed.


## Redesign D0a: settings for the new look, groups from config (3 Dec, branch `feat/site-config`, stacked on R4)

Plan: `uiRestructUpdate.md` Part 2, D0 (split: D0a backend settings, D0b frontend foundation).

1. `config/catalogue.ini` (new, `CatalogueIni`): `[catalogue.groups]` holds the categories shown inside another one
   (`confectionery = chocolate-bars, wafers, biscuits, marshmallow-cakes`). Read like `[logging.levels]`. A new group
   (tea = green-tea, black-tea) needs no code. Refused, the last good groups kept: a slug in two groups, a bad slug,
   a parent inside itself, a parent that is also a child (one level only). No section = today's group; an empty
   section = no groups.
2. The two typed-in lists are gone: `catalog_service.SUBCATEGORIES/PARENT_OF` (now `subcategories()`, `parent_of()`
   reading `cfg()` live; Koko uses them too) and `SUBCATEGORIES` in `features/catalogue/catalogue.ts`.
   `/public/categories` now sends each category's `parent`; the website works out the top level and the menu
   dropdowns from it (`topLevel`, `childrenOf`).
3. `config/site_ui.ini`: `new_look` (false; only while building), `products_page_size` (8), `pack_carousel_seconds`
   (30), `featured_ring_seconds` (40), `whatsapp_after_px` (300), with ranges; the frontend `SiteUi` type knows them
   (optional, so an older API means today's site).
4. Deploy: backend first (or together). A new frontend on an old API sees no `parent` and would show the
   subcategories at the top level of the menu.
5. Tests: `tests/test_catalogue_ini.py` (12: file rules, refused files, the API following the file live: parent,
   counts, product list, hiding with the parent). Frontend: a new test that a new group needs no code (failed first
   on the old code: "tea, green tea and black tea" instead of "tea"); the catalogue test categories carry `parent`.
6. Ran: the backend tests this touches (catalogue_ini, category_switch, koko_catalogue, seed_catalogue, config x3,
   content: 144 pass); frontend `tsc` + 135 tests + build + Tailwind same as main + no feature loops; headless
   Chrome on 8 pages with the new API: no JS errors. Not run: the full backend suite (stopped: the machine ran low
   on memory). Run it before merging.

7. Review pass 1 (1 important, 4 small; all fixed, tests first: 3 failed before the fix):
   i.    A parent that isn't a category (a typo `teas =`, or a group written before its category) made its children
         vanish from the website. Now `parent` is sent only when that parent is in the list; else the child is top
         level (public and admin lists, and the switch's reply).
   ii.   "Tea" and "tea" as two lines were silently merged: refused ("written twice"). A slug twice in one group:
         a clear message ("twice in the tea group").
   iii.  A request reads the groups once and passes them on, so a live edit can't mix old and new groups in one answer.
   iv.   `catalogue.ini` says the groups can't be set by a KJS__ env var, and that an unknown parent is ignored.
   Ran: the related backend tests, 147 pass.
   Pass 2 (no bugs; 5 small points): fixed 3. `catalogue.ini`'s header says the file is strict (a misspelt key
   refuses it); a `KJS__CATALOGUE__GROUPS` env var is ignored, reported by `env_problems`, and no longer shown as
   the source on the Settings page nor marks the file refused (`NO_ENV`, with a test). Not changed: Koko reads the
   groups once more inside one reply (an edit landing mid-reply could mix them; tiny window, threading the groups
   through three functions isn't worth it now); the new-look keys stay in `site_ui.ini` as the plan decided;
   deploy order is covered by item 4 (a new container starts with an empty page cache).
   Pass 3 (no bugs): fixed the important one: a misnamed groups section (`[catalogue.group]`, `[Catalogue.Groups]`)
   was skipped silently and today's group came back; now any section other than [catalogue] and [catalogue.groups]
   refuses the file (3 tests, failed first). `catalogue.ini`'s header no longer says an env var beats it, and says
   the API takes a change in ~3 s and the website within ~1 min; it says a dropdown's order comes from the
   categories' sort order. Left for backlog.md: (a) Koko's `_in_category` reads the groups again per call (pass the
   one read down); (b) older: on the home page ProductExplorer, a parent's tab count includes its subcategories'
   products but the tab lists only its own (filter on the parent and `childrenOf`), more likely now that any
   category can become a parent. The redesign replaces ProductExplorer, so fix it there.


## Redesign D0b: the new look's foundation (3 Dec, branch `feat/site-foundation`, stacked on D0a)

1. `frontend/src/shells/site/tokens.css`: the new look's colours, fonts and shapes as CSS variables, only inside
   `.site-new` (light) and `.dark .site-new` (dark). The public layout adds `site-new` when `site_ui.ini new_look`
   is true (off until go-live). Headings: Plus Jakarta Sans (already loaded). "Reduce motion" respected.
2. `tailwind.config.ts`: new names only (`site-*` colours, `rounded-site`, `shadow-site`, `max-w-site`), pointing at
   the variables. A restyle later = change the values in tokens.css.
3. `frontend/src/shared/ui/site/`: Container, Eyebrow, Card, Section, Button (link or button; outside links open a
   new tab), CopyButton (clipboard, with a fallback when the browser blocks it). Not used by a page yet (D4 on).
4. Checks, including corner cases and deliberate breaks:
   i.    Switch off: the page has no `site-new`, the JS per page is exactly main's (227 / 217 / 236 KB), no JS errors.
   ii.   Switch on (env override): `site-new` on, light tokens resolve; with `.dark` the dark ones; nothing outside
         the box gets them (the portal can't); headings use Plus Jakarta Sans. A change shows on the second visit
         after the 60 s cache (the first visit refreshes it in the background), as the ini files say.
   iii.  API down with the switch on: pages keep their last good settings, 200, no JS errors. Cold start (cache
         cleared) with the API down: the switch falls back to off (today's look).
   iv.   `tests/test_site_ui_new_look.py` (21): missing lines → defaults; both edges of every range accepted; just
         outside, not a number, 8.5, `maybe` → the whole file refused and the last good values kept (not the
         defaults); switch spellings; env beats file; the public config carries the new keys.
   v.    Not yet: CopyButton's break cases (clipboard blocked, not https): tested in D4 where the footer uses it.
5. Found by the break test, older than this work: with the API down, `/products` answers 500 (Next's error page):
   `products/page.tsx` doesn't catch a failed fetch (same on main). For backlog.md; D6 rebuilds that page and will
   show an empty state instead.
6. Ran: frontend `tsc`, 135 tests, build, Tailwind (no rule lost; 25 new for the new parts), no feature loops;
   backend: the new test file (21). Low memory: one site at a time, compared with main's recorded numbers.

7. Review pass 1 (2 important, 5 small; all fixed, each checked by a test or in the browser):
   i.    Body font: tokens.css named plain "Inter", but next/font loads it under its own name, so with the switch on
         the body would have fallen back to the system font. The font line is gone; the body keeps next/font's Inter.
         Browser: the body font is Inter and it is loaded.
   ii.   Heading classes ignored: `.site-new h2` outweighed a class like `text-white` (navy on navy = invisible).
         Now `:where()` (no weight). Browser: an h3 with `text-white tracking-wide` is white with its spacing; a
         plain h2 is navy, Plus Jakarta Sans, -0.03em.
   iii.  Colours are RGB channels, so opacity forms work: `bg-site-card/90` compiles to `rgb(var(--site-card) / 0.9)`
         (before: no CSS at all).
   iv.   CopyButton: the copy logic is `shared/lib/copy.ts`, tested with a fake browser (clipboard works; refused /
         missing → the old way; everything fails → false, never throws; the hidden copy is always removed; keyboard
         focus comes back; no document → false). If copying fails, the text shows next to the button, selectable,
         for as long as it takes to read it. No timer runs after the button is gone. No fixed 2 s in code.
   Ran: tsc, 138 frontend tests, build, headless Chrome with the switch on (7 pages, no JS errors), backend batch 1
   of the full suite: 314 pass (batches 2-4 next, one at a time).

8. Review pass 2 (2 important, 6 small; fixed, checked in the browser with the switch off and on):
   i.    Headings in <main> kept the old -0.015em: globals.css's `.site-public h1` outweighed the new default. That old
         rule now applies only when the new look is off (`.site-shell:not(.site-new) .site-public ...`). Browser: off,
         h1 -0.45px at 30px (today's -0.015em, unchanged); on, -0.9px (-0.03em); a heading's own class still wins.
   ii.   Popups placed on <body> (the enquiry form) got no tokens. The values now sit on `body:has(.site-new)`, like
         globals.css's dark mode. Browser: a `bg-site-card` div on <body> is white with the switch on.
   iii.  SITE_UI_FALLBACK (API down on a cold start) has the new keys with the ini defaults, so no sum with undefined.
   iv.   A refused copy keeps the text until the next click (it is for copying by hand). The hover glow uses the token.
         Dark mode's shadow is a transparent one, not `none` (which drops Tailwind's focus rings).
   v.    `test_the_repo_file_keeps_the_new_look_off` ignores a developer's own KJS__SITE_UI__NEW_LOOK.
   Ran: tsc, 138 frontend tests, build; backend batches 2 and 3: 329 and 430 pass.
   Full backend suite in 4 batches (low memory): 314 + 329 + 430 + 232 = 1,305 pass.

9. Review pass 3 (3 important, 3 small; fixed; checked in the browser and by tests):
   i.    Headings no longer get a colour from tokens.css: a heading in a box with `text-white` stays white (it was
         navy, unreadable on navy); Section's title says `text-site-navy` itself. Browser: white in a white-text box.
   ii.   The tokens sit on `.site-new` too, so a browser without `:has()` (older Firefox / Safari) still gets them
         inside the box (only popups on <body> miss out there). Browser: `--site-card` set on the box itself.
   iii.  copy: without a clipboard API the old way runs during the click, before any wait (browsers refuse it once
         the click is over); a clipboard API that throws at once still falls back. 2 new tests.
   iv.   A double click shows only the latest click's result; the page body behind the box uses the same colour,
         light and dark (overscroll, short pages); the copy tests put the real navigator/document back.
   Ran: tsc, 140 frontend tests, build, headless Chrome (switch on, 4 pages, no JS errors).

10. Review pass 4 (1 important, 7 small; fixed; review of D0b closed here, later points go to backlog.md):
   i.    The `new_look = maybe` test passed for the wrong reason (its file had `new_look` twice, a syntax error). The
         bad line is now the only one for its key, and the test checks the file wasn't refused for a repeated key.
         Proved by breaking the code on purpose: with `new_look` accepting any text, the test fails.
   ii.   The test setup clears a developer's KJS__SITE_UI__* vars (all 21 pass with KJS__SITE_UI__NEW_LOOK=true set).
   iii.  tokens.css: the body background rule outweighs globals.css's dark body whatever loads last; "reduce motion"
         also works without :has() and leaves loading spinners turning; popups on <body> get the new text colour.
   iv.   copy: `setSelectionRange` after `select()` (iPhone Safari leaves a readonly field unselected otherwise).
   v.    site_ui.ini says `new_look` is separate from `enabled` (today's refresh): new_look = true wins either way.
   Ran: 21 backend tests (with and without the env var), 140 frontend tests, tsc, build, headless Chrome.


## Redesign D1: Website builder backend (3 Dec, branch `feat/website-builder-backend`, stacked on D0b)

1. Tables (migration 0042; 0041 is notification_copies on main): `site_sections` (page, section, sort_order, on/off;
   one row per page+section) seeded with today's default order (19 rows), and `client_packs` (name, client, photo,
   on/off, order), empty. A test keeps migration 0042's defaults frozen (a section added to PAGES later needs no
   migration: it shows at the end, on).
2. `services/site_builder_service.py`: `PAGES` (the sections each page can show: code, each is a component). The
   layout always works: no rows, the module off, a section added in code later (shown at the end, on), or a row
   for a section the code dropped (ignored). Saving a page needs every section exactly once and at least one on;
   the page's rows are locked while saving; an audit row in the same transaction.
3. Client packs: a pack shows only switched on AND with a live photo (a removed photo hides it, never a broken
   picture); the "on" limit counts only packs switched on; name length from `website_builder.ini`.
4. Routes: `/api/v1/admin/site-builder/pages`, `/pages/{page}` (PUT), `/packs` (GET/POST), `/packs/{id}` (PATCH,
   DELETE): permission `website.layout`, module `website_builder`. Public, no login: `/public/site-layout`,
   `/public/client-packs` (work with the module off: the default order).
5. Permission `website.layout`; module `website_builder` (off when its line is missing; on in modules.ini; Admin >
   Website builder page `/admin/website-builder` in AREA_PAGES and frontend `shared/lib/modules.ts`);
   `config/website_builder.ini` (`client_packs_max` 24, `pack_name_max` 60). Pack photos: folder "client-packs" of
   owner "website", which needs `website.layout` (hero_service now has one permission per folder; hero pictures and
   partner logos still need `content.edit`).
6. Tests `tests/test_site_builder.py` (27), including deliberate breaks: no login 401, content.edit alone 403
   (routes and photo uploads), module off 404 and the site keeps the default order, another page's section, an
   unknown one, one twice, one forgotten, all off, malformed bodies, an unknown page, a section added / removed in
   code, saving twice (no duplicate rows), a pack without photo / switched off / photo removed, the limit (editing an
   on pack doesn't count; switching on does), name limits (exact edge, one over, spaces only), a photo from another
   folder, website.layout can't upload hero pictures, delete twice (404), audit rows.
7. Migration run both ways on the test database: downgrade removes both tables; upgrade recreates them with the 19
   rows in the code's order.
8. Also changed: `test_modules.py` (website_builder is opt-in, like breaks) and the modules.ini header saying so;
   `test_clean_test_data.py` keeps the two new tables (website content, like partner logos and hero).
9. Ran: full backend suite in 4 batches: 332 + 311 + 441 + 227 = 1,311 pass; frontend tsc + 140 tests.

10. Review pass 1 (2 important, 4 small; tests first: 4 failed before the fix):
   i.    `PATCH /packs/0` made a new pack (an id of 0 counted as "new"); `{"sort_order": 1}` gave a 500. Now `pack_id
         is None` means new, and the routes refuse ids below 1.
   ii.   Pack photo uploads followed `website_admin`'s switch, not `website_builder`'s. `core/modules.area_of_file()`
         gives a folder its own area (`client-packs` → `website_builder`); file_service uses it everywhere.
   iii.  A page's first save by two admins at once could hit the unique key (500): there was no row to lock yet.
         Now a lock on the page's name (`pg_advisory_xact_lock`). Test: two saves at once, both 200, 3 rows. Proved by
         removing the lock on purpose: the test then fails 3 times out of 3.
   iv.   The public pack list checks the photo by the same rules as saving (folder, public, not deleted): a photo made
         non-public later hides its pack (test).
   v.    The migration test compares 0042 with a frozen snapshot (it no longer pushes anyone to edit an applied
         migration when PAGES grows; a new section needs no migration).
   vi.   For backlog.md (older, the hero has it too): deleting a pack leaves its photo file stored and public.
   Ran: 32 builder tests; full backend suite in 4 batches, each alone: 332 + 311 + 441 + 232 = 1,316 pass.
   Pass 2 (no bugs; 5 small points; tests first, 3 failed before): two packs switched on at once could both pass the
   limit: a lock before counting (proved: without it the test fails 3 of 3); an empty edit (`{}`) changes nothing and
   writes no audit row; the "a field can't be set to nothing" rule moved from the route into the service. Not
   changed, for backlog.md: packs on but without a photo still count towards the limit (counting only packs with a
   photo would let the limit be passed when a photo is added later); a deleted pack's photo stays stored and public
   (older, the hero has it too).
   Pass 3 (1 important, 5 small; tests first, 4 failed before): with the area at "admin" (try it first) every visitor
   saw the admins' trial layout: the public site can't tell an admin from a visitor, so visitors get the saved
   layout and packs only when the area is "on" (else the defaults, no packs). An edit's reply never shows a photo
   removed since. Lengths are checked after trimming (a 78-character name with spaces around it was refused); very
   long texts get a clean 422. Not changed, for backlog.md: a deleted pack's photo stays public (older, as before).
   Pass 4 (no bugs; review of D1 closed, points for backlog.md / later steps):
   a. Files in the `client-packs` folder are public by id whether a pack uses them or not (photos of deleted packs,
      or uploaded while the area is "admin"/"off"): `_always_public` is per folder. Same older gap as hero pictures;
      fix both together (public only when used, or unpublish on delete).
   b. The on-limit counts packs without a live photo (decided above).
   c. "admin" (try it first) has no visitor-side preview: D2's admin screen shows the saved layout and packs from the
      admin routes, which work at "admin" level.
   d. DB reads per page load: the website reads /public/site-layout and /public/client-packs through serverGet's
      60 s cache, so the database is asked at most once a minute per server; no extra cache needed now.


## Redesign D2: Admin > Website builder screen (3 Dec, branch `feat/website-builder-admin`, stacked on D1)

1. `/admin/website-builder` (sidebar "Website builder", permission `website.layout`; hidden with the module off via
   AREA_PAGES): tabs Pages and Client packs; a link to Partner logos (SEO & Partners) for people with content.edit.
2. `features/website-builder/`: PagesAdmin (each page's sections; ▲ / ▼ to move, works by keyboard, no drag
   package; on/off; Save; "Unsaved changes", Undo; Save is off and says why when every section is off), PacksAdmin
   (add with a photo, change / remove photo, on/off, delete; says which packs are on but not shown for lack of a
   photo), PageBlocks (a website page from its saved section list, for D4 on), api.ts (siteLayout(), clientPacks();
   API down: the default order and no packs), sections.ts and order.ts (pure rules, tested).
3. Tests (lib.test.mjs, 3 new): moving past either end, an unknown index, the original list never changed; a page
   can't be saved empty or with a section twice; the website order keeps only known sections, each once, and never
   shows a blank page (empty list, junk, only unknown names → the defaults).
4. Browser (headless, dummy session, the builder's routes answered with realistic data): loads with the right
   order; ▲ on the first and ▼ on the last row are off; a move shows "Unsaved changes"; all switched off → Save off,
   the reason shown, and no request sent; one back on → Save sends the right list; after saving, no "unsaved".
   Client packs tab: the row, "on, no photo: not shown", the counter. One JS error comes from the portal frame's
   notice pop-ups with the fake (empty) answers: the same error on every portal page on main; not this screen.
5. Ran: tsc, 143 frontend tests, boundaries, build, the browser run above.

6. Review pass 1 (4 important, 5 small; fixed; each important one checked in headless Chrome with a deliberate break):
   i.    Two pages saved close together: the second save wrote the first page's old rows back on screen (a later
         save would then revert the website). Now a functional state update. Browser: Home's save answered slowly,
         Products saved meanwhile: Home keeps its new order, no false "unsaved".
   ii.   Add form: a failed second photo upload left the first photo, so the pack went live with the wrong one. Now a
         failed upload clears the photo and the file box. Browser: a.png ok, b.png refused → the pack is sent with
         no photo.
   iii.  At the limit nothing could be added. Now the new pack is added switched off, with a message. Browser: 1 of 1
         on → sent with is_active false.
   iv.   orderBlocks: when nothing the admin kept on has a block on that page yet, it showed every block (switched-off
         ones too). Now none, and PageBlocks shows the page's `fallback`. Test changed first (failed before).
   v.    Small: Order box 0-10000 whole numbers; a row's photo upload error is a toast on that row (browser: shown
         once); the Partner logos link also needs the website_admin area; the screen says saves reach visitors once
         the Website builder area is on for everyone; the client-name limit comes from the API (`client_max`).
   Ran: tsc, 143 frontend tests, boundaries, build, 41 backend builder tests, the browser scenarios above.

7. Review pass 2 (1 important, 7 small; all but one fixed; browser-checked with deliberate breaks):
   i.    Packs list reload race: an older, slower reload overwrote a newer one (wrong on/off and counter). Now only
         the newest answer is shown. Browser: A off (slow reload), then B on → B shows on, counter right.
   ii.   At the limit with an old count (another admin filled the last place): the server's too_many_packs now
         retries the pack switched off. Browser: first POST refused → second sent with is_active false, message shown.
   iii.  Row buttons: one request per row at a time, guarded by a ref (a state guard let a double click through:
         both clicks ran before the re-render; caught by the browser run, 2 DELETEs → now 1). Buttons greyed meanwhile.
   iv.   Separate busy flags (a row's photo upload no longer blocks the Add form with a wrong message); the pill says
         "hidden" with the reason as text (Pill capitalises); PageBlocks' `fallback` is now required (no blank page
         by forgetting it); the backend test reads the limits from the ini instead of 24 / 60.
   v.    Backlog (not fixed): uploaded pack photos nobody uses (failed save, replaced, deleted pack) stay as public
         files; same family as the hero / partner photo leftover already noted. Needs a cleanup job for website folders.
   Ran: tsc, 143 frontend tests, build, 41 backend builder tests, both browser scenario sets (pass 1 and 2).

8. Review pass 3 (1 important fixed, 3 small to the backlog):
   i.    Fixed: "Add pack" double submit could add the pack twice (the same state-guard flaw as the row buttons). Now
         a ref. Browser: two submits in the same moment → 1 POST.
   ii.   Backlog: the pack order range (0-10000) and the name minimum (2) are copied in the screen; send them from
         packs_for_admin like client_max (frontend/CLAUDE.md item 5).
   iii.  Backlog: opening /admin/website-builder without website.layout shows the tabs then a load error, not a
         "no access" screen (the API refuses, nothing leaks).
   iv.   Backlog: siteLayout() spreads any object answer (even an array) over the defaults; keep only keys whose value
         is a list of strings.
   Ran: tsc, 143 frontend tests, build, the double-submit browser check.


## Redesign D3: product pack fields (3 Dec, branch `feat/product-pack-fields`, stacked on D2)

1. Migration 0043: products get `blends`, `bulk_sizes`, `pack_kinds` (JSONB lists, default `[]`, empty for every
   product today; nothing guessed from the free-text pack_formats).
2. Rules (schemas/catalog.py `PackWords`): each entry trimmed, 1-40 characters, no "," "|" line break or tab (Admin
   writes a list as one comma line), at most 20, no repeats (case ignored). A wrong entry is refused with a message,
   never dropped. Null on an edit is refused; `[]` clears. Reading (`StoredWords`): a hand-edited odd value (not a
   list, numbers, blanks, repeats) is skipped, never breaks a product or the product list.
3. Admin > Products: three boxes (Pack kinds, Blends, Bulk sizes; comma separated). Only changed lists are sent.
4. Tests: backend test_product_pack_fields.py (15: save, trim, edit only what was sent, clear, 11 refusals, odd
   stored values, permission); mutation checks (repeat rule off → fails; stored-value guard off → fails). Frontend
   +1 (wordsFromText / wordsToText incl. junk and round trip). Browser (headless, dummy session): boxes filled from
   the product; an edit sends only blends, trimmed; the server's refusal is shown.
5. Ran: 189 catalogue / product / public / Koko / builder backend tests, tsc, 144 frontend tests, boundaries, build.

6. Review pass 1 (no blocking bugs; 2 small, both fixed):
   i.    A stored entry a save would refuse (a comma, "|", line break) was shown; Admin's next save would then quietly
         split "25 kg, 50 kg" into two. Reading now skips such entries (length excepted: a limit lowered later keeps
         showing what was saved). Test added.
   ii.   The limits (40 characters, 20 entries) were numbers in code; now config/catalogue.ini pack_word_max and
         pack_words_max, read at use. Test sets them through env vars and reloads.
   Ran: test_product_pack_fields.py + test_catalogue_ini.py (36).

7. Review pass 2 (1 important, 2 small; all fixed):
   i.    A refused list showed only "Please check the highlighted fields." with nothing highlighted. Admin > Products
         now names the box, entry and rule from the API's details ("Blends: each entry may appear only once";
         "Blends, entry 2: ..."); `fieldProblems` in features/catalogue (tested with junk). Browser: shown as such.
   ii.   Only `\r` `\n` `\t` were refused: now any character that isn't printable (`\u2028`, `\x85`, `\v`, NUL...). 4 tests.
   iii.  The length / count refusal tests are built from the ini's current limits (a live edit can't break them).
   Ran: 40 backend (pack fields + catalogue ini), tsc, 145 frontend tests, build, the browser check.

8. Review pass 3 (7 small; 3 fixed, 4 to the backlog):
   i.    Fixed: a no-break space pasted from a PDF or Word ("25 kg") was refused as invisible; other kinds of space
         now become a plain space (test). A test case held a literal U+2028: now written as an escape (plus a
         zero-width-space case). This file's item 7.ii had raw control characters: now escaped text.
   ii.   Backlog: fieldProblems shows ": ..." for a model-level error (empty key) and drops the column of a nested
         item error ("items.0.pieces" → "Items, entry 1: ..."); fall back to the general message / add the column.
   iii.  Backlog: fieldProblems is used for any error with details (a JSON decode error shows "12: ..."); use it only
         for code validation_error and known fields.
   iv.   Backlog: a huge list is checked entry by entry before the count limit refuses it; check the length first
         (a BeforeValidator on the list). Needs catalog.edit; the request size limit caps it.
   v.    Backlog: FIELD_LABELS sits between the imports in admin/products/page.tsx; move it below them.
   Ran: test_product_pack_fields.py (23).


## Redesign D4: the new look's header, footer and floating buttons (3 Dec, branch `feat/site-shell`, stacked on D3)

1. `shells/site/NewHeader` (logo, Explore Products, ☀/☾, staff login icon; no search, no other links), `NewFooter`
   (address, phone, email, each with a copy button; quick links Explore products, Private label, Partners if on,
   Contact, LinkedIn once `SITE.linkedin` is set), `FloatingButtons` (WhatsApp after site_ui.ini whatsapp_after_px;
   Koko keeps its own button), `floating.ts` (the pure rule).
2. The public layout picks old or new by `new_look`. The new look leaves out the old extras (top strip, ticker,
   hover sides, Connect pop-up, talk bubbles, offer box: removed at go-live, 6.5). With new_look false: unchanged.
3. Not built: a separate phone menu (the new header has one button and fits a 375 px phone, so it isn't needed).
   ThemeToggle takes its colours as a prop (default = today's, so the old header is unchanged).
4. Open question for Vineet: the company LinkedIn page's address (`SITE.linkedin`, empty: no link shown).
5. Tests: lib.test +1 (showWhatsApp: before / at / after; 0 and bad settings = always; a bad scroll value never
   shows it early). Browser (headless, the site pointed at a small fake API, run with new_look true and false):
   new header items; no "Connect with Sales"; 3 copy buttons; quick links; WhatsApp hidden at the top, shown after
   400 px, hidden again at the top; copy phone → clipboard holds the number and "Copied"; clipboard refused → the
   number shows next to the button; 375 px phone: no side scroll, header fits, button says "Products";
   new_look false → today's header back. No JS errors. (Lesson: clear .next/cache/fetch-cache between runs with
   different API answers, or the cached answer is used.)
6. Ran: tsc, 146 frontend tests, boundaries, build, the browser runs above.

7. Review pass 1 (2 important, 3 small):
   i.    Fixed: on a page too short to scroll whatsapp_after_px, WhatsApp never showed (and the new look had no other
         WhatsApp link). Now it shows at once there; rechecked when the page grows or the window resizes. Test first
         (failed before). Browser: short page (238 px of scroll) → shown; page made long → hidden at the top; shown
         after 400 px.
   ii.   Fixed: the new footer had lost the Careers (hr@) and WhatsApp links of today's footer; both back in Quick
         links.
   iii.  Fixed: the layout's `?? 300` copy of the default → SITE_UI_FALLBACK.
   iv.   Kept, by decision: site_ui.ini `enabled` doesn't switch off the new look (it switches the extras; the look
         itself is new_look; comment added). The old header still reads `f.partners` as before (not touched).
   Ran: tsc, 146 frontend tests, build, the browser run.

8. Review pass 2 (4 small, all fixed):
   i.    WhatsApp could stay hidden for good where a scrollbar or zoom stops the scroll just short of whatsapp_after_px:
         the visible height is now clientHeight (innerHeight counts a horizontal scrollbar) and the page bottom counts
         as reached (1 px tolerance). Test (299 of 300 → shown; 298 → not yet); my first version of it passed without
         the fix, rewritten, then checked: fails without the fix.
   ii.   No ResizeObserver (old iPhones): guarded, falls back to scroll / resize.
   iii.  The whole page is watched for growth too (not only <body>).
   iv.   The phone padding on Products never applied (px-5 won over px-4): now `max-sm:!px-4`; browser: 16px.
   Ran: tsc, 146 frontend tests, build, the browser run (no JS errors).

9. Review pass 3 (5 small; 1 fixed, 4 to the backlog):
   i.    Fixed: WhatsApp blinked on page changes (a short loading screen showed it, the longer page hid it). Once
         shown, it now stays for the visit. Browser: short page → shown; it grows → stays; a page long from the start
         → hidden at the top, shown after 400 px.
   ii.   Backlog: site_ui.ini `enabled = false` also removes the new header's ☀/☾ button and glow (they still use
         `enabled`); decide whether the new look keeps them on their own switches.
   iii.  Backlog: with whatsapp_after_px > 0 and no JS (or a hydration error) the floating button never shows; the
         footer link remains. A noscript / CSS fallback if wanted.
   iv.   Backlog: the ☀/☾ button is 36 px in the new header (neighbours 44 px): pass h-11 w-11 for phones.
   v.    Backlog: each scroll reads scrollHeight / clientHeight (a layout read); keep maxScroll from the resize
         callbacks and read only scrollY on scroll; or remove the listeners once the button is shown (it stays).


## Redesign D5: the new look's home page (3 Dec, branch `feat/site-home`, stacked on D4)

1. `features/showcase/` (new): HomeHero (headline from texts home.hero_title / hero_text, client logos, Explore
   Products, Get a quote, the pack carousel), PackCarousel (CSS only, the row drawn twice and slid half its width:
   no seam; pauses on hover / focus; reduced motion: still, scroll sideways, the copy left out), Stats, showcase.ts
   (heroLogos, cleanStats, loopSeconds). `features/enquiry/OfferLine` ("Planning a bulk order?").
2. Home page: with new_look, `NewHome` draws the "home" sections through PageBlocks in the Website builder's order;
   fallback = the hero (never blank). new_look false: today's page, untouched.
3. No coffee special cases (6.1): no coffeeOnly / coffee texts in the new page.
4. Tests: lib.test +1 (logos: trimmed, repeats / nameless skipped, a bad logo = no logo, only junk → the built-in
   names; numbers: only rows with both parts; loop seconds in 5-120, odd values → 30). Browser, 4 fake-API
   scenarios: full (order offer_line, stats, home_hero kept; junk number dropped; carousel 30 s; reduced motion:
   no slide, copies hidden, scrollable), empty (built-in names, no numbers, no carousel), only an unknown section
   saved (the hero fallback), layout and packs answering 500 (default order). Every scenario: one h1, no side
   scroll at 375 px, Get a quote opens the form, no JS errors. new_look false: today's home page.
5. Ran: tsc, 147 frontend tests, boundaries, build, the browser scenarios.

6. Review pass 1 (4 important, 2 small; all fixed, each checked in the browser):
   i.    Blank page: only `stats` on and no numbers saved → nothing. A section with nothing to show is now left out of
         the list, so that case falls back to the hero. Browser: shows the hero.
   ii.   No h1 with the hero switched off or moved: a hidden h1 is added then. Browser (offer_line, stats): one hidden h1.
   iii.  The loop jumped half a gap each cycle (gap-6 on the track): now mr-6 on each photo. Browser: the second copy
         starts at exactly half the track (1600 of 3200 px).
   iv.   Few packs slid into empty space: repeated in whole rounds to at least 8 per copy (`repeatToFill`, tested);
         only the first round is described to screen readers. Browser: 2 packs → 8 per copy, 2 described.
   v.    Small: the row is focusable (keyboard pause; reduced motion: scroll by arrow keys); the old home page reads
         the site settings once.
   Ran: tsc, 148 frontend tests, build, browser scenarios full / statsonly / nohero.

7. Review pass 2 (1 important, 5 small; 5 fixed):
   i.    The page title / description still came from the coffee texts with new_look on (coffeeOnly in
         generateMetadata). The new look now uses the general seo.home.* texts. Browser: new look "general title";
         new_look false keeps today's coffee title.
   ii.   Heading order with the hero moved down: the hidden h1 now comes first whenever the hero isn't the first
         section, and the hero's title is then an h2. Browser (offer_line, stats, home_hero): h1(hidden), h2, h2.
   iii.  Sections in the default order when no list is saved (blocks object = DEFAULT_LAYOUT order).
   iv.   Phones: the carousel paused for good after a tap (:hover sticks). Hover pause only with a real pointer;
         focus pause only for keyboard focus (:focus-visible).
   v.    Carousel photos not lazy (they slide in from outside the view and popped in).
   vi.   Not changed: the old home page awaits siteUi() before its other reads; the layout already made the same
         request, so Next answers it from the request's memo (no extra wait).
   Ran: tsc, 148 frontend tests, build, the browser checks above.

8. Review pass 3 (4 small, all fixed; nothing to the backlog):
   i.    The carousel's second copy (off screen, aria-hidden) loads lazily; the first copy at once. Browser: 8 lazy.
   ii.   The section order is worked out from the names before the blocks are made (no use of `names` before its
         declaration).
   iii.  The logo row's label is read (role="group").
   iv.   loopSeconds no longer repeats the backend's 5-120 range; only a value that can't be a duration uses 30.
   Ran: tsc, 148 frontend tests, build, browser scenarios full and statsonly (no JS errors).


## Redesign D6: the new look's products and category pages (3 Dec, branch `feat/site-catalogue`, stacked on D5)

1. features/catalogue: ProductTabs (All products · Private label), SiteProductCard, ProductList ("Show more" by
   site_ui.ini products_page_size; without JS every card is in the page), FeaturedRing (best sellers, the same CSS
   loop as the pack carousel), CategoryTiles (up to 4 photos, count, "Made to order"), shelves.ts (products grouped
   by top-level category, children inside their parent; the tile count = the list's length, so they never
   disagree: the old ProductExplorer count mismatch can't happen here). features/showcase: ClientPacksGrid.
2. /products (new look): the h1 always; the "products" sections through PageBlocks, each only when it has something
   (no best sellers: no ring). The API down → 200 with "not available right now" + catalogue request (today's page
   gives a 500: backlog item, fixed for the new look). Nothing published → "being published".
3. /categories/[slug] (new look): h1 + description + price sheet button; "category" sections (tabs, list with Show
   more, Packs we make). Unknown category → 404; API down → a notice, never a false 404 or a 500 (generateMetadata
   no longer throws either).
4. Tests: lib.test +1 (shelves: children in the parent, a child whose parent isn't shown stands alone, hidden /
   unknown categories left out, junk; best sellers once; page size, odd values → 8). Browser, 3 fake-API
   scenarios: full (tiles Coffee 12 / Confectionery 2 incl. its Wafers child / Tea "Made to order"; lists 8 of 12,
   Show more → 12; ring describes 2; packs grid; no-such → 404), API down (both pages 200 with notices), no
   products ("being published", "being added"). No side scroll, no JS errors. new_look false: today's pages.
   (Lesson: Git Bash turns a "/products" argument into a Windows path: MSYS_NO_PATHCONV=1.)
5. Ran: tsc, 149 frontend tests, boundaries, build, the browser scenarios.

6. Review pass 1 (1 important, 3 small fixed, 1 old):
   i.    "Show more" hid nothing: `hidden` on an <li> with the `flex` class (the class wins). My browser check counted
         the attribute, not what is visible, so it passed; now it measures the cards' size (failed first: 12/12).
         Now a `hidden` class on the later cards; the server already sends them hidden (no jump after loading); a
         <noscript> rule shows all cards without JS. Browser: 8 of 12 visible, Show more → 12.
   ii.   The category page's "not available" notice marked "All products" as the current page: no tab marked now.
   iii.  A category page always shows its product list, even when the saved list leaves product_list out (after the
         rest). Browser (category = client_packs, product_tabs): the list still shows. (/products with product_lists
         off keeps the tiles, which link to each category: left as the admin's choice.)
   iv.   Old, not changed: during `next build` without the API, a category could be cached as 404. The page reads
         with no-store, so it isn't pre-rendered; the old look does the same.
   Ran: tsc, build, browser scenarios cat and catnolist (no JS errors).

7. Review pass 2 (3 important, 2 small; all fixed, each checked in the browser):
   i.    Products failing but categories loading: every tile said "Made to order" next to the "not available" notice.
         No tiles then. Browser (products 500): only the notice.
   ii.   The best-sellers ring kept sliding while a keyboard user was on one of its links: paused while anything in
         the strip has keyboard focus (:has(:focus-visible)). Browser: 1 px in 1.5 s while focused (paused), 60 px
         after.
   iii.  /products could show only its heading (saved list with only empty sections): the fallback is now the product
         lists. Browser (products = featured_ring, no best sellers): the lists show.
   iv.   Without JS, "Show more" stayed and did nothing: hidden by the same <noscript> rule. Browser (scripts off):
         12 of 12 cards, no button.
   v.    The fallback numbers (40 s, 8) were copied: now only SITE_UI_FALLBACK, through `positive()` (tested).
   Ran: tsc, 149 frontend tests, boundaries, build, 4 browser runs (no JS errors).

8. Review pass 3 (1 important and 2 small fixed, 1 old to the backlog):
   i.    Fixed: /products could still show only the tabs (the tabs alone count as a shown section). With products
         published and no saved section but the tabs showing anything, the lists follow. Browser (products =
         product_tabs, featured_ring; no best sellers): the lists show.
   ii.   Fixed: after the last "Show more" keyboard focus fell to <body>; it now moves to the first card just shown.
         Browser (Enter on the button): focus on card 9.
   iii.  Fixed: positive() had its own `?? 1`; the fallback is now required (SITE_UI_FALLBACK only).
   iv.   Backlog (old): with the WHOLE API down, siteUi() falls back to new_look false, so the old pages run and still
         give a 500. The new look's notices only show while /public/config answers. Goes away at go-live (D10: the
         old pages and new_look are removed); until then, the old pages could catch too.
   Ran: tsc, 149 frontend tests, build, browser cattabsring and cat (no JS errors).


## Redesign D7: the new look's product page (3 Dec, branch `feat/site-product`, stacked on D6)

1. features/packs (new): packs.ts (iconFor: words → icon, unknown → a plain box; choiceMessage; hasPackData),
   PackIcons (SVG), PackPicker (pack kinds with icons, blends, bulk sizes from Admin > Products; click again to
   un-choose; "Get a quote" sends the choices with the enquiry, as the old configurator did), MoqFlow (4 steps with
   the product's minimum order). features/catalogue: ProductIntro (photo, name, badges, description, items, facts,
   downloads, WhatsApp), TypeNav (the category's other products; fewer than 2: none). enquiry: ProductEnquiry.
2. /products/[slug] (new look): the "product" sections through PageBlocks; pack picker only with pack data; order
   steps with pack data or a minimum order; type links with 2+ products. The intro always shows (after the rest if
   the saved list leaves it out); a hidden h1 first when it isn't the first section. Unknown → 404; API down → a
   notice (metadata too), never a 500.
3. Tests: lib.test +1 (icons by whole word: "Tincture" is not a tin; junk → box; message only of what was chosen;
   pack data only with a non-empty list). Browser, 3 scenarios: p1 (icons incl. "Refill cup" → box; steps "From
   100,000 sticks."; choices then quote form opens), p13 without pack data (no picker, no steps), unknown → 404;
   saved order enquiry, product_intro (hidden h1 first); API down (notice, 200). No side scroll, no JS errors.
4. Ran: tsc, 150 frontend tests, boundaries, build, the browser scenarios.

5. Review pass 1 (1 important, 3 small fixed, 1 old):
   i.    The new page had lost "Request price sheet" and "Get spec sheet" and ignored features.ini gated_actions. The
         enquiry section now has today's four actions (price sheet, spec sheet, sample, quote) in the new style, and
         shows only with gated_actions on. Browser: 4 buttons; gated_actions off → none.
   ii.   Icons: plurals ("Tins", "Cans") get the tin; a carton is a box, not a bag (test).
   iii.  A big category showed every product as a link: at most 12 (always with the current one) + "All N …".
         Browser (20 coffee products, on the 20th): 12 links incl. it, "All 20 coffee products".
   iv.   Pack lists shown each entry once (the API already does; a guard).
   v.    Old, not changed: with new_look off and the API down, today's product page still gives a 500 (goes at D10;
         same as D6 item 8.iv).
   Ran: tsc, 150 frontend tests, build, browser prod / prodbig / prodnogate (no JS errors).

6. Review pass 2 (1 important, 1 small; both fixed):
   i.    With gated_actions off the pack picker's own "Get a quote" still showed (quote leads against the switch).
         The picker now takes the switch: off → the choices only. Browser: off → picker, no quote button; on → both.
   ii.   Icon words matched the start of longer words ("Sticker" → stick, "Baggage" → bag): whole words now, plurals
         included; tests for Sticker, Baggage, Zipper, Jargon, Sticks, Pouches, Zip lock.
   (The whole-API-down case of today's page is already item 5.v.)
   Ran: tsc, 150 frontend tests, build, browser prodnogate / prod.

7. Review pass 3 (6 small; 4 fixed, 2 to the backlog):
   i.    Fixed: two "Get a quote" buttons on a product with the picker (only the picker's sends the choices): the
         enquiry section leaves its quote out then. Browser: p1 one quote button (the picker's) + 3; p13 all four.
   ii.   Fixed: icons, first match wins: carton / box words first ("Bulk carton" → box), bag before pouch ("Zip lock
         bag" → bag); "bulk" alone no longer means bag. Tests.
   iii.  Fixed: the picker's lists keep the admin's first spelling of a repeat (not the last).
   iv.   Backlog: TypeNav's 12-link cap is a number in code: move it to site_ui.ini (backend SiteUiIni key + the
         public config) with the other page sizes.
   v.    Backlog (known, item 5.v): today's product page 500 with the whole API down, until D10.
   Ran: tsc, 150 frontend tests, build, browser prod (p1, p13).


## Redesign D8: the new look's private label page with the 3D label demo (3 Dec, branch `feat/site-private-label`)

1. Dependency (agreed in the plan, decision 3): three 0.187.0 and @types/three 0.187.0, pinned exactly (released
   30 Oct). package.json +2 lines; package-lock.json only these.
2. features/private-label: label-art.ts (brand name trimmed, line breaks to spaces, control characters out, at most
   22 characters cut on whole characters; colours; font size 40-120 px; the idea message; drawLabel), LabelDemo
   (brand, colour, pack jar / tin / pouch; "Send this idea" sends them with the enquiry), LabelDemo3D (three.js:
   loaded with dynamic(..., { ssr: false }) only on this page; turns slowly unless reduced motion; drag to turn;
   stops drawing when scrolled away; frees the GPU memory on leaving; a lost GPU context → the still label),
   LabelRoute (4 steps). Without WebGL: the same label drawn flat, as a picture; three.js is then never loaded.
3. /private-label (new look): tabs (Private label marked), label_demo, label_route, enquiry through PageBlocks; the
   h1 always. The configurator is not part of the new look (removed at go-live).
4. Tests: lib.test +1 (empty / junk → "Your Brand"; 50 characters → 22; emoji cut between characters; line break
   and tab → spaces: this found a real bug, the words ran together, fixed; colours; size limits; idea message).
   Browser: three.js loaded 0 times on / and /products, once on /private-label, 0 times without WebGL; with WebGL
   the 3D canvas, without it the still label in the chosen colour (pixel checked); "Send this idea" opens the form;
   no side scroll, no JS errors. Screenshots: the name was too wide for the jar's front and the start showed its
   back; narrowed to about 80 degrees and turned to face you (checked again with reduced motion).
5. Ran: tsc, 151 frontend tests, boundaries, build, the browser checks and 2 screenshots.

6. Review pass 1 (2 important, 5 small fixed, 1 to the backlog):
   i.    Long names spilled round the back of the jar (the 40 px floor beat the width; my "narrowed" fix in item 4
         only moved the estimate). The font is now measured down until the name fits the front. Screenshot: a 28-
         character name sits on the front.
   ii.   "Send this idea" sent the label's shortened name, and "Your Brand" when nothing was typed. The enquiry now
         carries the name in full as typed (cleaned, up to 100 characters), or "no brand name yet". Tests first.
   iii.  Small, fixed: the WebGL test context and the 3D renderer's context are released (no pile-up across
         visits); hidden characters become spaces before squeezing (no double space); characters counted as people
         see them (a flag is one; Intl.Segmenter); the pouch has its own label canvas in its proportions (screenshot:
         not squashed); the 3D preview is a described picture for screen readers.
   iv.   Backlog: the demo's numbers (22 characters, 40-120 px, the turn speed) are in code; move them to an ini
         (site_ui.ini or a private_label.ini) through /public/config, with an on/off switch for the 3D demo.
   Ran: tsc, 151 frontend tests, build, 2 screenshots (long name on a jar, pouch).

7. Review pass 2 (6 small; 5 fixed, 1 already in the backlog):
   i.    three.js 0.187 needs WebGL2: only WebGL2 counts now, so a WebGL1-only phone gets the still label without
         downloading three.js.
   ii.   The brand box took 44 code units, the enquiry promises up to 100 characters: the box takes 100.
   iii.  A name of only invisible characters (zero-width space, direction override, BOM, C1 control) gave a blank
         label and an empty brand in the enquiry: all control and format characters go, except the joiner inside an
         emoji (a family stays whole). Tests; mutation check: the old cleaning fails them.
   iv.   A lost GPU context (a phone backgrounding the tab) switched to the still label for the whole visit: it now
         waits up to 3 s, after the tab is visible again, for the context to come back.
   v.    Three imports of the same feature in the page: one.
   vi.   The numbers in code: already the backlog item in 6.iv.
   Ran: tsc, 151 frontend tests, boundaries, build, the browser check with and without WebGL (no JS errors).

8. Review pass 3 (1 important and 3 small fixed, 1 still in the backlog):
   i.    Fixed: a name still too wide at the smallest font (22 W's) was drawn at full width round the back. The
         brand line now also gets the front's width as fillText's maxWidth. Screenshot: 22 W's on the front.
   ii.   Fixed: ZWJ / ZWNJ between letters are kept (Hindi, Telugu half-forms and conjuncts), and the tag characters
         of a subdivision flag (England, Scotland, Wales). Tests.
   iii.  Fixed: a " in the brand name becomes ” in the enquiry (a name could otherwise fake a second choice).
   iv.   Backlog (as 6.iv): the demo's numbers in code (22, 100, 40-120 px, 14 px, 3000 ms, the turn speed) and no
         on/off switch for the 3D demo: move to an ini through /public/config.
   Ran: tsc, 151 frontend tests, build, 1 screenshot.


## Redesign D9: partners, contact and 404 in the new look (3 Dec, branch `feat/site-other-pages`, stacked on D8)

1. features/contact/ContactBoxes (address, phone / WhatsApp, email, each with a copy button), now used by the new
   footer too (the same boxes were written out there; one copy now).
2. /partners (new look): the same content and form (benefits, who can apply, how it works, what buyers can order),
   in the new style; still a 404 with features.ini partners off; the form shows even if the categories don't load.
3. /contact (new look): the contact boxes with copy buttons next to the enquiry form.
4. 404 (new look): the message, Explore Products and Home, phone and email; the status stays 404. siteUi() never
   throws, so the page always shows.
5. Browser at 375 px, the new look on and off: partners 200 with the form; contact with 3 copy buttons and the form;
   an unknown address 404 with both links; partners off → 404; new_look off → today's pages. No side scroll, no JS
   errors.
6. Ran: tsc, 151 frontend tests, boundaries, build, the browser runs.

7. Review pass 1 (6 small; 5 fixed, 1 kept on purpose):
   i.    The new 404 had lost "WhatsApp us" (error pages give phone, WhatsApp and email): back. Its links are plain
         <a> again, like ErrorPanel (a full page load out of a page that went wrong). Browser: both links, tel,
         WhatsApp, mailto.
   ii.   "Phone / WhatsApp" box had only a tel: link: "Chat on WhatsApp" added.
   iii.  Dark mode: the step cards on the navy band (partners, MoqFlow, LabelRoute) had white borders on a band that
         turns light: border-site-bg/20 now. Browser: light rgba(248,250,252,.2) on navy; dark rgba(10,16,28,.2) on
         the light band.
   iv.   CopyButton's comment names ContactBoxes now.
   v.    Kept: /contact shows the boxes in the page and in the footer (the footer is the same on every page).
   Ran: tsc, 151 frontend tests, build, the browser check.

8. Review pass 2 (4 small; 1 fixed, 3 noted):
   i.    Fixed: the footer linked WhatsApp twice (the phone box's new link + the quick link): the phone box's link
         now shows only on the contact page.
   ii.   No change: the 404's siteUi() is the same cached request as the layout's (serverGet is React cache() per
         request + Next's 60 s fetch cache), so no extra API call.
   iii.  Kept (as 7.v): /contact shows the boxes in the page and the footer.
   iv.   Backlog: the 404's "Need help now?" line copies ErrorPanel's by hand (rel already differs); a shared
         HelpLine for both at D10, when the old 404 goes anyway.
   Ran: tsc.

9. Review pass 3 (3 small; 2 fixed, 1 already in the backlog):
   i.    ContactBoxes has its own `whatsapp` prop (not tied to the layout's `wide`), and the label says
         "Phone / WhatsApp" only where the WhatsApp link shows. Page check: footer "Phone"; /contact page
         "Phone / WhatsApp" + "Chat on WhatsApp", its footer "Phone".
   ii.   The shared HelpLine: 8.iv (D10).
   Ran: tsc, 151 frontend tests, build, the page check.


## Roles P1: real roles in the backend (3 Dec, branch `feat/roles-backend`, stacked on D9 for migration order)

1. roles table (models/role.py: name unique ignoring case, permissions, is_locked, is_default (one at most), version)
   and users.role_id + users.role_permissions (a copy of the role's permissions). New permission roles.manage.
2. Migration 0044 (not 0041: 0042/0043 are taken): the 5 starting roles (frozen copy); tech@kjsindia.com → Super
   admin; old admins → Admin; everyone else → Staff (their extra ticks stay). Stops with a message when staff exist
   but tech@ doesn't ("nothing was changed": Postgres runs it in one transaction). Safe to run again. The tests'
   database migrates with last run's rows still in it, so conftest sets KJS_ROLES_ALLOW_NO_SUPER_ADMIN=1 (tests only).
3. effective_permissions(user) = the role's permissions + the person's extras, no DB read (the copy is refreshed in
   the same transaction by role_service). No role yet → the old rule (admin = everything but roles.manage). Every
   caller changed from (u.role, u.permissions) to (u).
4. users.role stays and follows the role ("admin" when the role gives every permission but roles.manage). So the 46
   `role == "admin"` checks (the plan said ~17; most mean "full access": monitoring of everyone, all files...) keep
   their meaning unchanged: nothing visible changes (P1's promise). Replacing them is not needed for roles to work.
5. role_service: the 7 rules. Rule 2 "only people below you" = their permissions a strict subset of yours (so an
   admin can't change an admin, decision 17); a sign-up still pending is left to approve/reject. Rule 3: extras
   only (the default role isn't counted, or HR, which has no leads.view, could approve nobody). roles.manage only
   in the locked Super admin role. Rule 5 on demote and switch-off. Stale saves (version) refused.
6. API (module `roles`, on): GET /admin/roles and PUT /admin/roles/people/{id} (staff.approve; the rules apply);
   POST / PATCH / DELETE /admin/roles (roles.manage). /auth/me gives role_name; UserOut gives role_id.
   config/roles.ini (roles_max 20, name_max 40) + RolesIni.
7. The staff form's admin / employee choice still works: on create, and on edit only when it changes (an HR person's
   phone edit keeps them HR), it gives the Admin role or the default role.
8. Tests: test_roles.py (19: each role's permissions and /auth/me; Admin role = old admin; HR can't open
   monitoring, staff no admin route, manager can't approve; admin can't change admin / super admin / self; nobody
   gives what they don't have; HR vs Manager neither below; super admin changes anyone but self; last super admin;
   only the super admin manages roles; locked Super admin; edits reach people at once; stale save refused; delete
   in use needs move_to; one default; the migration stops without tech@, then fills, again no change). Mutation
   checks: rule 2 off, stale check off, refresh off, migration stop off → each fails a test.
   Changed: test_staff_manage (admin → other admin is now 403 not_below_you), test_clean_test_data (roles kept).
9. Ran: the whole backend suite in 4 batches (332 + 351 + 439 + 245 = 1,367 after the fixes).

10. Review pass 1 (6 important, 1 small; all fixed; 6 tests first, each failed before):
   i.    HR (no leads.view) could manage no Staff at all: leads.view, the baseline every account starts with, is not
         counted in "below you" or "give". Test: HR switches off Staff and gives the Staff role.
   ii.   leads.view copied into everyone's extras kept it after a role dropped it: with a role, only the chosen extras
         are stored (approve, permissions, create), and the migration takes the copied leads.view out of extras
         (access unchanged: Staff and Admin have it). Tests: a role without leads.view takes it away; the migration
         drops the copy and the person's access stays the same.
   iii.  An approver could approve someone into a strong default role (Admin made the default): approval checks the
         role too. Test.
   iv.   Two super admins demoting each other at once could leave none: the last-super-admin check takes the roles
         lock before counting (no test: a race; by reading).
   v.    roles.manage as a personal extra (even from the super admin): refused; it comes only with the Super admin
         role. Test.
   vi.   The migration needs tech@kjsindia.com ACTIVE (a disabled one would leave nobody to manage roles). Test.
   vii.  Small: a role switch from the staff form is in the user.updated audit (role_id before / after).
   Ran: test_roles.py (25), the staff / auth / admin / modules / clean files (161).

11. Review pass 2 (4 important, 2 small; all fixed):
   i.    The form's "admin" choice found the Admin role by name: renamed or deleted, it set users.role "admin" with a
         Staff role (a half admin the 46 old checks would trust). Now refused (409 no_admin_role, "pick the role"),
         and users.role always follows the role after an edit. Test (failed first; mutation: refusal off → fails).
   ii.   Deadlock: a role save locks the roles lock then people's rows; assign / status / edit locked the person then
         the roles lock. They now take the roles lock first (role_service.lock).
   iii.  A pending sign-up with a role above yours (Admin made the default) could be rejected or edited: its role
         must be within yours now, in every path (_check_can_manage). Test (mutation: off → fails).
   iv.   approve()'s old non-admin check counted leads.view and refused HR's usual tick: removed (check_can_give
         covers it, baseline not counted). Test.
   v.    Small: uq_roles_one_default in the model too; the router comment names the real route.
   Ran: test_roles.py (28); the staff files one by one and together (164). One earlier run of them hung with no DB
   connection open, right after the mutation check had swapped files; it didn't happen again (2 more runs).

12. Review pass 3 (4 important, 3 small; 4 + 2 fixed, 1 to the backlog):
   i.    The locked Super admin role kept its stored list: a permission added to the code later would never reach it,
         and users.role would flip to "employee" for Admin / Super admin people. Now the locked role means every
         permission in the code (role_permissions(), sync_locked_role at a super admin's login and with the starting
         roles), and users.role "admin" = the frozen 16 permissions of 0044 (LEGACY_ADMIN_CORE). Test.
   ii.   No way to get a super admin (new install whose first admin isn't tech@, or tech@ made as Staff): at login,
         the active tech@kjsindia.com becomes Super admin when nobody active is (role_service.at_login). Test.
   iii.  Rollback lost the access people had from HR / Manager / custom roles: downgrade merges each non-admin's role
         permissions into their own list first (give_back_role_permissions). Test.
   iv.   create_user made the Firebase login before a role refusal (no_admin_role / not yours): the role is decided and
         checked before any Firebase call. Test (no Firebase call made).
   v.    Small, fixed: approve() takes the roles lock then the person's row (same order everywhere); the migration's
         stop counts active accounts only.
   vi.   Backlog (a decision for Vineet): giving a role EQUAL to your own is allowed (an Admin makes an Admin, HR makes
         HR, as admins create admins today); afterwards you can't manage that person. Refuse equal roles?
   Ran: test_roles.py (32); batch 1 of the whole suite (332). Batches 2-4 were stopped by the system for low memory
   (not a failure): to run again when memory allows. Committed locally, NOT pushed until they pass.
   Then (Vineet, "divide the test in small batches"): files 24-89 in 10 batches of 8, one at a time: all passed
   (1,048 + batch 1's 332 = 1,380). Pushed.

13. Decision 18 (Vineet, 3 Dec): giving a role equal to your own is a checkbox at approval: a new permission
   roles.give_equal ("May give a role equal to their own"), listed on the approval form's ticks by itself (the
   form reads /admin/permissions; no frontend change). Without it, a role you give must be below yours
   (check_can_give(..., role=True): assign, create, edit, approve, a pending sign-up's role); the super admin gives any.
   The Admin role has it (it's in ADMIN_BASE, and in 0044's frozen list), so admins still make admins; HR, Manager and
   Staff don't. Tests (3, failed first): HR without it can't give HR, with it can; admins make admins; the tick is
   on the approval form's list. Ran: test_roles.py (35), the staff / permission files (171).

14. Review of the decision-18 addition (5 important, 1 old, 1 small; all fixed; tests first):
   i.    HR could change an ACTIVE person's role through the new route (every other route: "only an admin changes an
         existing account"): assign_role refuses it for non-admins (403 admins_only); a sign-up's role HR may still
         set, and the equal-role tick is about that (decision 18). Two earlier tests moved to a pending sign-up.
   ii.   Unticking one of the 16 admin permissions on a full-admin role would quietly make all its people "employee"
         (losing admin powers): refused (422 would_drop_admins, "make a new role and move people").
   iii.  A new role kept the person's extras (a demoted HR kept leads.view_all): a role change (assign, move on delete)
         clears the extras; audited.
   iv.   The staff form's admin / employee word replaced a person's real role (HR, Manager, custom) with Admin or Staff:
         for someone with a role it is refused (409 use_role_picker). P2's picker changes roles.
   v.    tech@ was made super admin at any login with no ACTIVE super admin (a switched-off one too): only at first
         setup now (nobody holds the role).
   vi.   Old: profile photos used "target not admin or actor admin": now the same "only people below you" rule.
   vii.  Small: approve() checked the pending role twice; once now.
   Ran: test_roles.py (40), staff / profile / files / permission files (152).


## Redesign D10: go-live (3 Dec, branch `chore/site-go-live`, stacked on P1; decision 19)

1. The new look is the only look: every public page's old branch and the `new_look` switch removed (pages, layout,
   404). `site-new` stays as the class every website style is scoped to (the portal never sees them).
2. Deleted (6.5) with their settings and admin parts: hero slides (HeroCarousel, the slides part of Admin > Website >
   Hero, its API and service; the numbers stay as "Home numbers"), search (HomeSearch), the configurator, the offers
   ticker (admin tab, API, service), the offer box and its pop-ups (OfferDock), the top strip, talk bubbles, Connect
   pop-up, hover-grow sides, steps / counters, the old header / footer / phone menu, the old catalogue parts
   (CategoryMenu, ProductExplorer, RecommendedProducts, HomeProductCard, CategoryGrid, ProductCard, CardImage,
   CatalogueContext), PartnerStrip, GatedActions: 26 files. Keys removed: site_ui.ini (slides, reveal, steps, top
   strip, partner strip, slide limit, talk, typing search, bubbles, idle, offer box, pop-ups, form times, new_look)
   and features.ini (offers_ticker, configurator, connect_popup); the talk.* and offer.* texts. Lead sources
   configurator and website_offer refused for new leads (old leads keep them; their labels stay in reports).
3. Kept on purpose: the hero_slides and offers tables (only their code went; dropping them deletes data: a later
   migration after a backup, backlog); the "hero" picture folder (old pictures stay served); history.ts (the page-view
   tracker uses it); SafeLink (now tested directly, for the next link field); the pop-up activity lines (not in 6.5).
4. Footer: LinkedIn https://www.linkedin.com/company/kjs-india-pvt-ltd/ (decision 19). HelpLine shared by ErrorPanel
   and the 404 (D9 backlog 8.iv done).
5. Tests: removed with their parts (test_site_talk.py; the slide / offer tests); test_site_ui_new_look.py →
   test_site_ui_pages.py (theme_toggle where new_look was); the offer-link security test now checks SafeLink itself.
   Lead sources: configurator / website_offer → 422.
6. Ran: tsc, 148 frontend tests, build; browser: all 8 public pages 200 (404 for an unknown one) with the new look,
   LinkedIn in the footer, no old-site text, lists and Show more, no JS errors (the fake API still sends new_look
   false: ignored); the whole backend suite in 12 batches of 8 files (1,375 passed).
7. Not edited (task branch rule): docs/memory.md, backlog.md, kb.md, learning-log mention the old parts.

8. Review pass 1 (1 important, 5 small; all fixed):
   i.    scripts/e2e/api_e2e.py still added an offer and read features["configurator"] (KeyError, the run stops):
         it now checks the offers route is gone and a configurator lead gets 422; WEB_LEADS = 3.
   ii.   The coffee-only texts (coffee.home.hero_text, coffee.seo.home.*) were still editable but read by nothing:
         removed (TEXTS, the Text & SEO "coffee." case, their test).
   iii.  LeadSource still allowed 'configurator' (the API refuses it): removed from the type and its label.
   iv.   Viewed products were still saved in the browser with nothing reading them (RecommendedProducts etc. gone):
         TrackView and history.ts removed (and their 2 tests).
   v.    Unused `or_` import; the siteUi() comment no longer promises "the old look".
   Ran: tsc, 146 frontend tests, build, test_content + test_config (47).

9. Review pass 2 (1 important, 4 small; all fixed):
   i.    Regenerating the private-label front door (useindex) put LabelDemo3D back in it (D8 had taken it out): the
         private-label page could load three.js up front. Removed again. Browser: three.js loaded 0 times on /,
         /products and on /private-label without WebGL. (Lesson: check index.ts after useindex for browser-only files.)
   ii.   Dead code: the offer form's "Website visitor (offer form)" name fallback; coffeeOnly / focusText /
         HomeProduct / toHomeProduct and the old search helpers (and their 3 tests).
   iii.  Comments: ErrorPanel (no longer the 404's), NewFooter (LinkedIn is set), Reveal (reveal_left_to_right gone).
   iv.   Website insights: add_to_enquiry and configurator removed from the tracked buttons (default and
         site_insights.ini; nothing tags them now); their labels stay for old clicks; 2 tests moved to spec_sheet.
   Ran: tsc, 143 frontend tests, build, the browser check; config / content / lead / insights files one by one.

10. Review pass 3 (2 important fixed, 2 small to the backlog):
   i.    The two end-to-end scripts still looked for the old site. api_e2e.py: /private-label needles are the new page's
         ("Your brand, our factory", "Start your private label"); the home check looks for the headline only (products
         are on /products). browser_e2e.mjs: new needles for / and /private-label; the old home checks (green card
         gap, Recommended, live product count, quick view) removed; best sellers checked in /products' strip; offer
         badges checked on /products and a category page. Both scripts parse (node --check, py_compile); not run
         end to end here (they need the full stack).
   ii.   Found by it: the new product cards had no "Up to X% OFF" badge (the old cards had it): added to SiteProductCard.
         Page check: the offered product shows it on /products and its category; others don't.
   iii.  Backlog: Website insights only reports buttons in its list, so past add_to_enquiry / configurator clicks no
         longer show (also for dates before go-live). Add the names found in the period's clicks to the report.
   iv.   Backlog: pictures can still be uploaded to the old "hero" folder (nothing shows them): refuse new uploads
         there, keep serving the old ones; with the hero_slides / offers tables clean-up (after a backup).
   Ran: tsc, build, the badge page check.


## Roles P2: the roles screens (3 Dec, branch `feat/roles-frontend`, stacked on D10)

1. shared/lib/can.ts: can(me, permission), fullAccess(me) (the server's "full access" flag, users.role admin), roleLabel.
   The frontend's `role === 'admin'` checks on ME now use them: the dashboard's own can() → can(me, …); the rest
   (approvals' rejected tab, users list, monitoring heading, login redirect, portal shell, the form's add-title
   option) → fullAccess(me), because the server still decides those by its full-access flag (replacing them with a
   single permission would show buttons the server refuses). Checks on the OTHER person's flag (u.role) stay: they
   mirror the server's rules for that person.
2. features/roles: RolesAdmin (Settings > Roles, /admin/settings/roles: the roles with locked / default / people;
   name, ticks grouped by area, Save with the role's version, "New people get this role", Delete with a move-to role
   when people have it; roles.manage never offered; the Super admin role read-only), RolePicker (a person's page:
   their role now, choose and change; the server's message shown), roles.ts (grouping, set compare, toggle; tested).
3. Sidebar "Roles" (roles.manage); Settings links to it; the `roles` area in modules.ts (kept in step with backend).
4. The person page: the role picker for staff.approve holders (the server decides who may give what); the form's
   admin / employee box only when making an account (the server refuses it for an existing person:
   use_role_picker). Users list "Access" and the account badge show the role's name (fallback Admin / Staff).
5. Tests: lib.test +2 (can / fullAccess / roleLabel incl. junk; roles grouping incl. an unknown area, set compare,
   toggle). Browser (dummy session, the roles routes faked): the list, Super admin read-only, HR's ticks, a tick saved
   with version 4, Manager's delete blocked until a move-to role is picked then DELETE ?move_to=5, a new role POSTed,
   the picker shows "Staff" and PUTs role 3, no admin checkbox when editing. (2 JS errors: the portal's notice
   pop-ups with the fake empty data, as on every portal page since D2.)
6. Ran: tsc, 145 frontend tests, boundaries, build, the browser run.

7. Review pass 1 (4 important, 1 small; all fixed):
   i.    After a role change, saving the person's details sent the form's old admin / employee word (refused,
         use_role_picker): the edit form no longer sends `role` (only a new account does).
   ii.   After a role change, the extras box still held the old ticks (Save would bring them back): it restarts when
         the role or the extras change (key).
   iii.  HR saw the picker on active accounts, which the server refuses (admins only): shown to full-access people,
         or for a waiting sign-up.
   iv.   The picker offered every role (Super admin, roles above yours): only roles the server would let you give
         (givableRoles, the same rules as role_service.check_can_give incl. the equal-role tick; tested).
   v.    Small: on /admin/settings/roles both Manage settings and Roles were marked current: only the longest match.
   Ran: tsc, 146 frontend tests, build, the browser run (one sidebar link current: Roles).

8. Review pass 2 (1 important, 1 old, 7 small; all fixed, Vineet: "r u fixing all bugs?"):
   i.    After a refused save / default / delete the editor kept the old version and people count, so every retry was
         refused too: it reloads the roles (keeping what was typed).
   ii.   Old: the dashboard's Permissions column showed only the extras (an HR person: empty): the role's name and the
         role's permissions plus the extras.
   iii.  Roles area off: no /admin/roles request (users list, picker, dashboard); Settings' Roles button follows the
         area.
   iv.   The picker with no role to give: a short note, not an empty list.
   v.    "Add role" now says it was added.
   vi.   The extras box restarts only on a role change (its own save no longer reloads it and jumps the page).
   vii.  The equal-role test really tests the tick now (a role with exactly their permissions); mutation: the tick
         check removed → fails.
   viii. Role names are squeezed like the server does (a double space doesn't keep Save on).
   ix.   The dashboard's roles request runs on plain true / false inputs (no repeat if `me` is a new object).
   Ran: tsc, 146 frontend tests, build, the browser run.

9. Review pass 3 (2 important fixed, 1 small fixed, 4 small in the backlog):
   Fixed:
   i.    Right after "Add role" its editor opened empty (picked before the reload had it), so a save from there would
         wipe the ticks just sent: the new role is picked after the reload (browser: name and tick shown).
   ii.   A person with no role (no roles yet, before 0044, or the roles area off) could no longer be made admin / employee:
         the form's box shows, and `role` is sent, for a person whose role_id is empty (the server still accepts it).
   iii.  The "added" message no longer says "tick its permissions and save" (they were already sent).
   Backlog (small):
   a.    A second Save clicked during the reload after a save sends the old version (refused, then the reload fixes it).
         Could keep Save off until the reload ends.
   b.    A full-access admin sees the picker on another admin (not the super admin), and the server refuses
         (not_below_you). Could hide it with the same "below me" rule as the server.
   c.    If /admin/roles fails, the picker just disappears: could show an error with Try again.
   d.    Fallback words differ: the users list says "Employee", the account badge "Staff" (only when no role name).
   Ran: tsc, 146 frontend tests, build, the browser run.


## Site look vs the design (3 Dec, branch `fix/site-logo-stats`)

Vineet: "check the ui, why it's not matching" (twins.kjsindia.com vs the design artifact).
1. Why: (a) test data on twins (12 "AUTOTEST" client logos without pictures, "AUTOTEST stat 0-3" numbers, no
   client pack photos so the carousel is hidden); (b) code: the header / footer used the white-letter logo on the
   light theme (invisible); the numbers weren't styled like the design; the carousel sat under the words instead of
   beside them and the logos were small (hidden on twins because no pack photos are uploaded); (c) by the plan:
   enquiry steps on Private label, contact as the footer, hero words from Admin > Website > Text.
2. Fixed (this PR): Kjs-dark.png on the light theme, Kjs.png on the dark one (header, footer); numbers as in the
   design (label over a line, big outlined number, gold "+", left-aligned; splitStat tested incl. junk); hero in
   two columns on wide screens when there are packs; client logos in white tiles (bg-[#fff]: globals.css turns
   .bg-white dark on the dark theme).
3. Checked in the browser (fake API): light and dark at 1440, phone at 390. Ran tsc, 147 tests, boundaries, build.
4. Review pass 1 (3 important, 3 small; all fixed):
   i.    "400 tons" showed as "400tons" with "tons" in gold: only a short symbol ending (+ % x k) is split off.
   ii.   A long number could break in half on a tablet: three columns from md, a smaller minimum size, no wrapping.
   iii.  Phrases ("Since 2020", "400 tons") were huge outlines: only plain numbers get the outline; words are plain
         text (isNumberStat, tested). Browser at 768: "1,000+" on one line, phrases readable.
   iv.   The dark theme's logo also loads early (priority on both).
   v.    splitStat's comment sat between cleanStats' comment and cleanStats: moved.
   vi.   A logo without a picture is a white tile of the same size, so a mixed row lines up.
   Ran: tsc, 148 tests, build, browser at 768.
5. Review pass 2 (2 important, 2 small; all fixed):
   i.    "Over 400+" showed as "Over 400" (the ending cut off, then only the number shown): the choice is made on the
         whole value; a phrase is shown exactly as typed.
   ii.   A long number ("2020–2025", "10,000,000+") ran into the next column: the big outlined look only up to 6
         characters before the ending; longer is plain text.
   iii.  "10 k+" lost its space: kept as typed.
   iv.   The footer's other-theme logo loaded only after switching theme: both load at once (eager).
   Browser at 768: "1,000+" and "10 k+" outlined, "Over 400+" and "2020–2025" plain. Ran: tsc, 148 tests, build.
6. Review pass 3 (1 important, 1 small; both fixed, nothing for the backlog):
   i.    "100000+" passed the 6-character limit but is too wide on a tablet: limited by width instead (a digit or
         an ending sign counts 1, a separator or space half, at most 6), so "10,000+" and "100000+" are plain text.
   ii.   A browser without text outlines would show no number: solid by default, transparent only under
         @supports (-webkit-text-stroke) (checked in the built CSS).
   Ran: tsc, 148 tests, build.

## Remove the Lead Harvester (4 Dec, branch `chore/remove-lead-harvester`)

Vineet: "remove the lead harvester completely, including UI": it is being built as a separate system; later this
one will only receive its data through an API.
1. Removed: the Client Schedulers page and menu item, the harvest API, model, schemas, services (harvest_service,
   harvest_filter, harvest_net) and its background job, `HarvestIni`, `config/harvest.ini`, the `lead_harvester`
   area (backend and frontend), `HARVEST_*` in `.env.example`, and the 5 harvest test files.
2. Migration 0045 drops `harvest_runs` and `harvest_sources` (decided: no backup, the data goes). Downgrade puts
   them back empty. Buyer records the harvester added ("Harvester - <date>" lists) are not touched.
3. Edge cases checked (script, no DB): a leftover `lead_harvester` line in modules.ini only skips that line (chat,
   batches, order boards stay off, even on a first start); a leftover harvest.ini, `KJS__HARVEST__*` or
   `KJS__MODULES__LEAD_HARVESTER` is ignored with a start-up warning; old links to /admin/client-schedulers have
   no area (page not found). New test `test_lead_harvester_is_gone`.
4. For later (the API for the new system): its duplicate check (leads + buyer records by email / phone) and
   DPDP filter are in the old `harvest_filter.py`, and the SSRF guard in `harvest_net.py` (git history).
5. Docs: README, uiRestructUpdate.md, kb.md (SSRF, DNS rebinding, savepoint). track / memory / backlog (R75) left
   for the merge.
6. Ran: 1279 backend tests, 148 frontend tests, tsc (0 source errors; stale .next* folders list the old page
   until the next build), migration down and up on the test DB.
