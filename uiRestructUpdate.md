# Frontend restructure, website redesign, and roles: plan

Status: plan agreed, all decisions answered, not started (2 Dec 2026). Nothing in the code has changed yet.
Order: **Part 1, restructure the frontend by feature**, then **Part 2, redesign the public website** into that
structure and **Part 3, real roles with a super admin**. Parts 2 and 3 can run in parallel, one developer each.
Out of scope for now: restructuring the backend, and the menu cleanup and phone approvals from `adminRolesPlan.md` (later).
Part 3 replaces Part B of `adminRolesPlan.md`.
The admin and employee UI keep their look. They are only moved into feature folders. New admin screens:
Settings > Roles (Part 3), Admin > Website builder and the pack fields in Admin > Products (Part 2).
Design: https://claude.ai/artifact/LR4CJBcgSNo8JzAKhM2JqM (one HTML file, about 107 images).

## 1. Goals

1. One feature = one folder. Adding a feature means adding a folder. Removing one means deleting a folder.
2. The next redesign is a restyle, not a rewrite: one token file, and pages built from blocks.
3. Switching something on or off in admin or an ini file is the only step needed. A new category (tea,
   confectionery...) shows up everywhere by itself. If it ever needs a developer, that is a bug in the design.
4. No category, product, client or brand name is typed into code.

## 2. Target structure

```
frontend/src/
  app/                    routes only. A page puts features together and holds no logic of its own (URLs unchanged)
  features/<name>/        components/  api.ts  types.ts  hooks.ts  config.ts (fallbacks)  index.ts (front door)
  shells/
    site/                 SiteHeader, SiteFooter, MobileNav, ThemeToggle, ProgressBar, JsonLd, theme
    portal/               PortalShell, SidebarNav, AccountMenu, Bell, nav-order
  shared/
    ui/                   DataTable, Toast, StatTile, charts, icons, ui.tsx, Msg, FileList, FilePreview, LoadError, Loading,
                          Spinner, Reveal, ErrorPanel, NavigationProgress
    lib/                  api client, me (useMe), logger, safe-url, history, server-wake, preview, firebase, modules,
                          portal-session, assets, people, brief, site
```

Each feature folder matches its `config/<name>.ini` and its module switch where one exists.

## 3. Rules

1. Imports point one way: `app` → `shells` → `features` → `shared`. Never backwards. (The frames in `shells` show
   feature parts, such as the bells; features read the signed-in user from `shared/lib/me.ts`, never from the frame.)
2. Outside a feature, import from its `index.ts` (front door), or directly from a file the front door re-exports
   (a public file). Files the front door doesn't list are private. Browser code (`'use client'`) imports the exact
   public file, so a page never ships a whole feature for one helper. (`frontend/package.json` has
   `"sideEffects": ["*.css"]` so the bundler can drop unused parts of a front door; measured: every page's JS is
   the same size as on main.)
3. No loops: if A imports B, B never imports A.
4. Something used by 2 or more features moves to `shared/`. Something used by one feature stays inside it.
5. No category, product, client or brand name typed into code. That data comes from admin or ini.
6. Tunable numbers come from ini (through the API). `features/<name>/config.ts` holds only fallbacks.

Checked by `frontend/tests/boundaries.test.mjs`: a small Node test that reads every import line and fails on
rules 1 to 3. No new package (the frontend has no ESLint today).

## 4. File map (Part 1)

`?` = settle in step R0, because the file may serve more than one feature.

| Feature | Components | lib | Main pages |
|---|---|---|---|
| catalogue | CategoryGrid, ProductCard, OfferBadge, home/CategoryMenu, home/ProductExplorer, home/HomeProductCard, home/RecommendedProducts, home/HomeSearch, home/CardImage, home/CatalogueContext | catalogue | products, categories, admin/products |
| enquiry | EnquiryButton, EnquiryForm, CountryPicker, GatedActions | countries, countries-data | many website pages |
| private-label | Configurator | | private-label |
| partners | PartnerForm, home/PartnerStrip | partners | partners, home |
| website-content | home/HeroCarousel, home/CountUp, home/StepsLightUp, OffersTicker, SiteTopStrip, ConnectPopup, HoverGrowSides, talk/OfferDock, talk/TalkBubble, talk/useTalkPage | talk, site, assets ? | home |
| website-admin | HeroAdmin, ShowcaseAdmin | | admin/website |
| site-insights | SiteTracker, TrackView, reports/WebsiteInsights, JsonLd ? | insights | public layout, admin/analytics |
| koko | KokoChatWidget | | public layout, admin/koko, employee/koko-leads |
| contact | WhatsAppButton | | public layout, contact |
| leads | LeadsTable, ImportLeads, LeadSourceList, ExtraColumns | people ? | admin/leads, employee/contacts, employee/internal-leads |
| assign | PlanEditor ? | | admin/auto-assign (client-schedulers removed 4 Dec: the Lead Harvester moves to a separate system) |
| attendance | TodayCard ? | | employee/attendance, admin/team-attendance, admin/holidays |
| breaks | | breaks | employee/dashboard ? |
| boards | BoardDetail, BoardHistory | | admin + employee order-boards, employee/batches ? |
| chat | chat/ChatList, chat/MessagePane, chat/NewChat | chat | employee/chat |
| monitoring | MonitorBell | monitoring | admin/monitoring, employee/monitoring |
| notifications | NoticePopups, ReportProblem ? | notice-popups, updates | portal shell |
| users | UserCard, UserForm, PermissionsBox, PersonPicker | | admin/users |
| approvals | ApproveCard ? | | admin/approvals |
| reports | reports/BusinessReport | | admin/analytics, admin/dashboard |
| files | FileList, FilePreview | | many (or shared/ui ?) |

`lib/api.ts` is split: the HTTP client and shared types go to `shared/lib/api.ts`, and each feature's calls go to `features/<name>/api.ts`.

## 5. Part 1 phases: restructure (move-only PRs: `git mv` and fixed imports, no logic or look changes)

| # | Branch | What | Done when |
|---|---|---|---|
| R0 | (no code) | Review section 4, settle every `?`. Merge or close open frontend branches. Short freeze on frontend feature work | Both developers sign off |
| R1 | `refactor/fe-shared-shells` | `shared/ui`, `shared/lib`, `shells/site`, `shells/portal`, split `api.ts` | Checks in section 9 |
| R2 | `refactor/fe-<feature>` | One feature per PR (about 21), website features first, then portal | Checks in section 9, the feature's pages clicked through |
| R3 | `chore/fe-boundaries` | `boundaries.test.mjs`, remove the empty `components/` and `lib/` folders | Test passes with no exceptions |
| R4 | `docs/fe-structure` | frontend/CLAUDE.md, AGENTS.md, the docs/prompt.md new-feature checklist (frontend part) | Reviewed |

After each merge, the other developer pulls main before continuing.

## 6. Part 2: the redesign

### 6.1 Where everything comes from

| What | Source | Changed by | Deploy? |
|---|---|---|---|
| Colours, fonts, spacing | `shells/site/tokens.css` (headings: Plus Jakarta Sans only) | Developer | Yes |
| Which sections each page shows, and their order | **Admin > Website builder** (permission `website.layout`) | People with `website.layout` | No |
| Client brand packs (13 photos today: Nescafé Sunrise, Horlicks Jar...) | **Admin > Website builder**, photos in R2 | People with `website.layout` | No |
| Client logos (Nestlé, Unilever, Mayora...) | BrandPartner, managed in **Admin > Website builder** | People with `website.layout` | No |
| Texts, SEO | Admin > Website > Text & SEO | Marketing | No |
| 400+ / 100+ / 2020 | HeroStat (Admin > Website > Hero, stats part) | Marketing | No |
| Categories, products, on/off | Admin > Products (`is_active`) through `/public/categories` and `/public/products` | Business team | No, about 60 s |
| Featured ring | Products marked "best seller" | Business team | No |
| Subcategory groups | `config/catalogue.ini` (today typed into `lib/catalogue.ts` and `catalog_service.py`) | Admin | No |
| Pack formats, MOQ, **blends, bulk sizes, pack kinds** per product | **Database: product fields, edited in Admin > Products** (new fields, migration) | Business team | No |
| Private label demo products | Products marked "private label" | Business team | No |
| Images | Changeable photos (client packs, logos) in R2 via the Website builder; fixed icons and the KJS logo in `public/` | | |

Nothing is special-cased for coffee: the new site doesn't use `coffeeOnly()` or the `coffee.*` texts.
Adding a category (tea, confectionery...) in Admin > Products, or switching one on or off, shows up on every page with no code.

### 6.2 New feature: Website builder

One feature for "what the website shows", with one admin screen and one permission.
- **Permission** `website.layout` (new key in `core/permissions.py`). Only people whose role or ticks include it
  can open the screen, and the server checks it on every save. Every change is written to the activity log.
- **Module switch** `website_builder` in `modules.ini`, and `config/website_builder.ini` (for example the most client packs, image size).
- **Screen: Admin > Website builder**, with three tabs:
  1. **Pages**: for each page, the sections in order. Switch each one on or off and drag to reorder.
     Only sections the page supports can be added. A page can't be left empty.
  2. **Client packs**: add, remove, reorder and switch on or off the pack photos (name, client, photo).
  3. **Client logos**: today's partner-logo list (BrandPartner), moved here.
- **Data**: new tables `site_sections` (page, section, sort_order, is_active) and `client_packs` (name, client,
  file_id, sort_order, is_active). The migration seeds today's default order and the 13 packs.
- **Code**: backend `models/site_builder.py`, `services/site_builder_service.py`, `api/v1/endpoints/site_builder.py`,
  tests for the allowed AND the forbidden user. Frontend `features/website-builder/` (the admin screen + `PageBlocks`,
  which renders a page from the section list).
- If the API is unreachable, `PageBlocks` uses the default order from `features/website-builder/config.ts`, so a page is never blank.

### 6.3 Other new and changed folders

```
shells/site/            tokens.css, site.css, new Header, Footer (contact boxes + copy buttons), MobileNav, FloatingButtons
features/catalogue/     + CategoryTiles (4 product photos each), ProductList ("show more"), FeaturedRing, ProductTabs
                        + pack fields in the Admin > Products edit form (blends, bulk sizes, pack kinds)
features/packs/         PackPicker, MoqFlow, PackIcons (SVG; an unknown pack type gets a plain icon)
features/showcase/      HomeHero (title, client logos, CTA), PackCarousel, Stats, ClientPacksGrid
features/private-label/ LabelDemo3D (three.js, browser only), label-art.ts, LabelRoute (4 steps). Configurator removed
features/enquiry/       + OfferLine ("Planning a bulk order?")
features/contact/       + ContactBoxes
features/koko/          the robot-look button, the real chat
shared/ui/              + Button, Card, Eyebrow, Section, Container, CopyButton
```

Rules:
- All new styles are under `.site-new`. No bare `.btn`, `.card`, `.eyebrow`, `.wrap`, so the portal is safe.
- One token set and one heading font (Plus Jakarta Sans, already loaded).
- Dark mode uses our `.dark` class and the existing `themeScript`. The artifact's `data-kjs` isn't used.
- Server components by default (public pages stay server-rendered). Only the moving parts are `'use client'`.
- Each section has its own empty and error state. If one section fails, the rest of the page still shows.
- While being built, the new site is hidden behind `new_look = false`. At go-live the old site is deleted (no fallback kept).

### 6.4 Pages (the same URLs; no `#` pages)

| URL | Sections (default order, changeable in the Website builder) | Artifact part |
|---|---|---|
| `/` | home_hero (title, client logos, CTA, pack carousel), stats, offer_line | Home |
| `/products` | product_tabs, featured_ring, category_tiles, product_lists | Explore Products |
| `/categories/[slug]` | product_tabs, product_list, client_packs | `#cat-x`, "Coffee we pack" |
| `/products/[slug]` | product_intro; for products with pack data: type_nav, pack_picker, moq_flow, enquiry | `#coffee-x`, for any category |
| `/private-label` | product_tabs, label_demo (3D), label_route, enquiry | Private label |
| `/partners`, `/contact`, 404 | Restyled with the same parts | Not in the artifact |

Header: logo, Explore Products (→ `/products`), theme, admin icon (→ `/employee/login`). **No search box.**
Footer: address, phone and email with copy buttons, quick links (products, private label, **partners, contact**, LinkedIn).
Partners and Contact are in the footer only.
The artifact's "Products on the site" admin page isn't built. Admin > Products already does this.

| Artifact link | Ours |
|---|---|
| …chatgpt.site/quote.html, "Get a quote" | EnquiryButton |
| …chatgpt.site/staff-login.html | `/employee/login` |
| …chatgpt.site/partners.html | `/partners` |
| kjsindia.com "Explore Our Capabilities" | `/products` |

### 6.5 Removed at go-live

Today's site parts that the new site doesn't keep. They're deleted, with their settings, texts and admin parts:
- Hero slides (HeroCarousel and the slides part of Admin > Website > Hero; the stats stay)
- Search (HomeSearch, the typing examples, `typing_search`)
- Configurator (private label form)
- Offers ticker, "Get your offer" box (OfferDock), top info strip, talk bubbles, Connect pop-up, hover-grow sides
  (and their keys in site_ui.ini / features.ini and the `talk.*` and `offer.*` texts)

### 6.6 Config and database changes

`config/site_ui.ini`: new keys, with the rules added to `SiteUiIni` and tests:
```
new_look = false                ; only while building. false = today's website. Removed at go-live
products_page_size = 8          ; before "Show more". 4 to 48
pack_carousel_seconds = 30      ; 5 to 120
featured_ring_seconds = 40      ; 5 to 120
whatsapp_after_px = 300         ; 0 to 2000
```
`config/catalogue.ini` (new, `CatalogueIni` + tests): subcategory groups, replacing the two typed-in lists:
```
confectionery = chocolate-bars, wafers, biscuits, marshmallow-cakes
```
`config/website_builder.ini` (new): limits for the Website builder.

Migrations (take the next free numbers and check open PRs; roles come first):
- products: `blends`, `bulk_sizes`, `pack_kinds` (lists). Edited in Admin > Products (permission `catalog.edit`).
- `site_sections` and `client_packs` tables, seeded with today's defaults.

The ini file names stay as they are. Renaming them waits for the backend restructure.

### 6.7 Part 2 phases (one PR each, after R3)

| # | Branch | What |
|---|---|---|
| D0 | `feat/site-foundation` | tokens.css, shared/ui parts, `new_look` switch, site_ui.ini keys, catalogue.ini + backend tests |
| D1 | `feat/website-builder-backend` | `website.layout` permission, site_sections + client_packs tables, API, tests (allowed + forbidden) |
| D2 | `feat/website-builder-admin` | Admin > Website builder (Pages, Client packs, Client logos), `PageBlocks` |
| D3 | `feat/product-pack-fields` | Migration for blends, bulk sizes, pack kinds; the fields in Admin > Products; tests |
| D4 | `feat/site-shell` | Header, footer, mobile nav, floating WhatsApp/Koko. The layout picks old or new by `new_look` |
| D5 | `feat/site-home` | home_hero, pack carousel, stats, offer line |
| D6 | `feat/site-catalogue` | /products, /categories/[slug]: tabs, featured ring, tiles, lists, client packs grid |
| D7 | `feat/site-product-page` | /products/[slug]: intro, type nav, pack picker, MOQ flow, pack icons (any category) |
| D8 | `feat/site-private-label` | 3D demo (three.js pinned, `dynamic(..., { ssr: false })`, still image without WebGL), route |
| D9 | `feat/site-other-pages` | partners, contact, 404, loading screens |
| D10 | `chore/site-go-live` | Check on UAT (twins.kjsindia.com) with `new_look = true`. Then this PR deletes the old site, the switch and everything in 6.5; sitemap, SEO, tests. Deployed as the go-live |

## 7. Part 3: real roles with a super admin

### 7.1 Today
- `users.role` is only `admin` or `employee`. Admin = every permission. Employee = `leads.view` plus the extras
  ticked for that person (`users.permissions`, the PermissionsBox).
- 15 permission keys in `backend/app/core/permissions.py`. Routes already check permissions, not role names
  (`require_permission`), except about 17 `role == "admin"` checks in the backend and about 20 in the frontend.

### 7.2 What changes
- **A role is a named bundle of permissions.** People get a role, so the same ticks aren't repeated person by person.
  Per-person extra ticks stay, on top of the role, for exceptions.
- **Roles can be added, renamed, edited and deleted** by the super admin (new permission `roles.manage`).
- **Starting roles** (all editable except Super admin):

| Role | Permissions (suggested) |
|---|---|
| Super admin | Everything, including `roles.manage`. Locked: can't be edited, emptied or deleted |
| Admin | Everything except `roles.manage` |
| HR | staff.approve, attendance.manage, calendar.edit, tasks.assign, audit.view |
| Manager | leads.view, leads.view_all, boards.manage, assign.manage, tasks.assign, monitoring.view, monitoring.approve |
| Staff (default for new people) | leads.view |

### 7.3 Who can change whom (enforced on the server)
1. **Only the super admin** creates, edits and deletes roles.
2. **You can only change people below you:** someone whose permissions are all within yours, and fewer.
   So an admin can change HR, Manager and Staff, but not another admin, not a super admin and not themselves.
   The super admin can change everyone.
3. **You can't give a permission you don't have** yourself.
4. **Nobody changes their own role or permissions.**
5. **There's always at least one super admin.** The last one can't be demoted or deleted.
6. **A role still in use can't be deleted** until you pick the role its people move to.
7. Every role or permission change is written to the activity log in the same transaction.

### 7.4 Data and migration
- New `roles` table: id, name (unique), permissions (list), is_locked, is_default, created/updated (who and when).
- `users.role_id` → `roles`. The old `users.role` column stays for one release, so a rollback works.
- Migration 0041 (check open PRs for the number) creates the 5 roles. tech@kjsindia.com becomes Super admin;
  **if that account doesn't exist, the migration stops with a clear message.** Today's admins → Admin; employees → Staff.
  Running it twice changes nothing.
- `effective_permissions()` = the role's permissions + the person's extras.
- `/auth/me` returns the role name and the permissions. The frontend checks permissions only, never role names.

### 7.5 Where it lives
- Backend: `models/role.py`, `services/role_service.py`, `api/v1/endpoints/roles.py`, `tests/test_roles*.py`,
  `config/roles.ini` (for example the most roles allowed) + `RolesIni`, module switch `roles` in modules.ini.
  (It moves to `modules/roles/` when the backend is restructured.)
- Frontend: `features/roles/`: the Roles tab in Settings (roles on the left, permission ticks grouped by area,
  Save, Delete), a role picker in Manage employees, and a `can(permission)` helper used everywhere instead of `role === 'admin'`.

### 7.6 Part 3 phases (after R3)

| # | Branch | What |
|---|---|---|
| P1 | `feat/roles-backend` | Table, migration, `effective_permissions`, the 7 safety rules, replace the ~17 backend role checks, API, tests. Nothing visible changes yet |
| P2 | `feat/roles-frontend` | `can()` helper, replace the ~20 frontend role checks, Roles tab, role picker |
| P3 | (no code) | UAT: log in as each role and check what it can and can't open |

Tests (written first, made to fail first):
- Every current admin gets the same answers as before, on every admin route.
- HR can't open monitoring. Manager can't approve staff. Staff sees no admin route, even by typing the URL.
- An admin can't change another admin, a super admin or themselves. Nobody can give a permission they don't have.
- Deleting the last super admin, emptying Super admin, deleting a role in use, and two people editing one role at once are all refused cleanly.
- The migration: the super admin account is missing → it stops; it's run twice → no change.

Deploy: back up the database → deploy → the migration runs → log in as tech@kjsindia.com → Settings > Roles.
Rollback: revert the release. `users.role` is still there.

## 8. Decisions (all answered 2 Dec 2026)

Restructure:
1. Claude makes the R1–R4 PRs and the team reviews them. Freeze on other frontend work: 2–3 days. No open frontend branches.
2. The `?` files: ApproveCard → features/approvals, PlanEditor → features/boards (corrected 3 Dec: it edits an order
   board's plan; the file map had guessed assign), TodayCard → features/attendance,
   ReportProblem → features/notifications, FileList + FilePreview → shared/ui, JsonLd → shells/site,
   assets.ts + people.ts → shared/lib, employee/batches → features/assign (corrected 3 Dec: it lists auto-assigned
   buyer records; the file map had guessed boards).

Redesign:
3. **three.js: yes**, pinned to an exact version, loaded only on `/private-label`, with a still image on phones without WebGL.
4. **Pack data (blends, bulk sizes, pack kinds): in the database now**, edited in Admin > Products (phase D3).
5. **Old site: deleted at go-live.** The `new_look` switch is used only while building. Category on/off switches stay and work as today.
6. **Partners and Contact: footer only.**
7. **Section order: an admin screen now (Website builder)**, protected by the new permission `website.layout`.
8. **Hero slides: dropped.** The stats stay.
9. **Client brand packs and logos: allowed.** Managed in the same Website builder feature (section 6.2).
10. **Heading font: Plus Jakarta Sans** only.
11. **Search: dropped.**
12. **Private label: only the 3D demo.** The Configurator is removed.
13. **Old extras: none kept.** Offers ticker, "Get your offer" box, top info strip, talk bubbles, Connect pop-up and hover-grow sides are deleted.
14. **Images: split.** Changeable photos in R2 through the Website builder; fixed icons and the KJS logo in `public/`.

Roles:
15. **The 5 starting roles as in section 7.2.** Later, only the super admin can add new roles or delete roles (except Super admin itself).
16. **tech@kjsindia.com is the only super admin at the start.**
17. **Admins can't change other admins.** Only the super admin can.
18. **Giving a role equal to your own: a checkbox** (permission `roles.give_equal`, "May give a role equal to their
    own"), ticked or not when the employee is approved. Without it you only give roles below your own. The Admin role has it
    (admins still make admins); HR, Manager and Staff don't. (Vineet, 3 Dec)
19. **D10 go-live: go** (Vineet, 3 Dec). The footer's LinkedIn: https://www.linkedin.com/company/kjs-india-pvt-ltd/

## 9. Risks

| Risk | Handling |
|---|---|
| A moved file breaks an import or a page | Move-only PRs, `tsc` + build in every PR, the feature's pages clicked through |
| Rebase pain during the restructure | Freeze (R0), small PRs merged the same day |
| Portal styles break | `.site-new` scoping, only new Tailwind names, one portal page checked per PR |
| Dark or white flash | Keep `themeScript` and `.dark` |
| three.js | Pinned, only on `/private-label`, ported from r128 (no `outputEncoding`/`sRGBEncoding`), fallback image |
| Slow first load (13+ pack photos, endless loops) | `next/image`, lazy below the fold, animations pause off screen or when the tab is hidden, "reduce motion" respected |
| Hydration errors | Timers, localStorage, animation only in `useEffect` |
| Old links, Google | Same URLs; sitemap checked in D10 |
| Website insights | Real routes, so SiteTracker and TrackView keep working |
| Removed parts leave dead admin screens or settings | Everything in 6.5 is deleted in D10, with its ini keys, texts and admin parts |
| Deploy | Docker build checked; `deploy/` is behind the server |
| Roles: someone loses access after the migration | Test that every current admin gets the same answers; `users.role` kept for rollback |
| Roles: the last super admin locks themselves out | Server rule 5, plus a test |

## 10. Checks for every PR

1. `npx next typegen`, then `npx tsc --noEmit`, `npm test` (with the boundaries test from R3 on) and `npm run build`.
   Backend tests too if an ini file changed.
2. Restructure PRs: the pages look and work exactly as before (website, one admin page, one employee page).
3. Redesign PRs (until D10): `new_look = false` shows today's site unchanged. `new_look = true`: light, dark, phone width, "reduce motion".
4. Switch a test category off in admin: it disappears from every page within about 60 s. Switch it on: it comes back.
5. `git diff main --stat` shows only the files you meant to change. The other developer reviews and opens the pages.

## Progress (kept up to date while working)

| Step | Branch / PR | State |
|---|---|---|
| R0 | — | Done: decisions answered, no open frontend branches |
| R1 | `refactor/fe-shared-shells` / #173 | Done: 3 review passes (fixes in; pass-3 notes in tempV). Waiting for merge |
| R2a | `refactor/fe-website-catalogue` / #174 (stacked on #173) | Done: 3 review passes. Waiting for merge |
| R2b | `refactor/fe-website-content` / #175 (stacked on #174) | Done: 3 review passes (pass 3 clean). Waiting for merge |
| R2c | `refactor/fe-sales-people` / #176 (stacked on #175) | Done: 3 review passes. Waiting for merge |
| R2d | `refactor/fe-portal-rest` / #177 (stacked on #176) | Done: 3 review passes. Waiting for merge |
| R3 | `chore/fe-boundaries` / #178 (stacked on #177) | Done: 4 review passes, all fixed (test on TypeScript's parser; 31 planted violations caught). Waiting for merge |
| R4 | `docs/fe-structure` / #179 (stacked on #178) | Done: 3 review passes, all fixed. Waiting for merge |
| D0a | `feat/site-config` / #180 (stacked on #179) | Done: 3 review passes, fixes in. Full backend suite still to run (stopped: low memory) |
| D0b | `feat/site-foundation` / #181 (stacked on #180) | Done: 4 review passes, all fixed. Full backend suite 1,305 pass |
| D1 | `feat/website-builder-backend` / #182 (stacked on #181) | Done: 4 review passes, all fixed. Migration 0042. Full backend suite 1,316 pass |
| D2 | `feat/website-builder-admin` / #183 (stacked on #182) | Done (3 review passes; backlog in tempV D2 item 8) |
| D3 | `feat/product-pack-fields` / #184 (stacked on #183) | Done (3 review passes; backlog in tempV D3 item 8) |
| D4 | `feat/site-shell` / #185 (stacked on #184) | Done (3 review passes; backlog in tempV D4 item 9) |
| D5 | `feat/site-home` / #186 (stacked on #185) | Done (3 review passes; nothing left for the backlog) |
| D6 | `feat/site-catalogue` / #187 (stacked on #186) | Done (3 review passes; backlog in tempV D6 item 8) |
| D7 | `feat/site-product` / #188 (stacked on #187) | Done (3 review passes; backlog in tempV D7 item 7) |
| D8 | `feat/site-private-label` / #189 (stacked on #188) | Done (3 review passes; backlog in tempV D8 items 6.iv / 8.iv) |
| D9 | `feat/site-other-pages` / #190 (stacked on #189) | Done (3 review passes; backlog in tempV D9 item 8.iv) |
| P1 | `feat/roles-backend` / #191 (stacked on #190) | Done (3 reviews + a review of decision 18; backlog in tempV) |
| D10 | `chore/site-go-live` / #192 (stacked on #191) | Done (3 review passes; backlog in tempV D10 item 10) |
| P2 | `feat/roles-frontend` / #193 (stacked on #192) | Done: 3 review passes; rest in docs/tempV.md |
| P3 | (no code) | For Vineet / team: UAT, log in as each role and check what it can and cannot open |

Notes:
- R2 is done as 4 PRs grouped by area (R2a website catalogue side, R2b website content, R2c sales and people,
  R2d rest of the portal), one commit per feature. Mechanical moves; 21 separate PRs would add review rounds, not safety.
- Each R2 PR is stacked on the previous branch until it merges.
- Every step also runs: `next start` + local API (pages answer 200) and a headless Chrome smoke test (no JS errors).
- Portal pages: compared main vs branch in headless Chrome with a dummy session and locally faked API answers (no real
  login: it would send the test password to the real Firebase project). Output must be identical.
- JS per page (gzip, declared scripts) compared with main.
- Low memory (~4 GB free): one heavy job at a time; backend suite in batches; one review at a time.
- Every step: corner cases and deliberate breaks (bad config, API down, cold cache, edges of ranges).
- Helper homes settled: updates.ts → shared/lib, PersonPicker → shared/ui, history.ts → features/catalogue,
  the InsightsConfig type → shared/lib/api.ts.
