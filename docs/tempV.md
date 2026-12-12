# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Excel / CSV preview read in the browser with read-excel-file; SheetJS removed (10 Dec, `feat/sheet-preview-browser`)

Why: the deploy after #39/#41 hung at `npm ci`: the VPS can't reach cdn.sheetjs.com (a download from a container
timed out after 3 min 49 s; npm downloads took < 0.5 s). `xlsx` was the only package from outside npm, used only by
the in-page Excel/CSV preview. Earlier deploys reused cached packages, so nobody noticed.
Tried first: reading on the server with openpyxl (#42, closed unmerged). Three review rounds each found a crafted
file that got past its memory caps (renamed parts, millions of cells in a row, huge styles, CSV quote tricks):
openpyxl isn't built for hostile files. Reading in the browser can only slow the viewer's own tab.
Compared: exceljs (unmaintained since Oct 2023, 169 packages, 8 audit findings) vs read-excel-file (7 packages,
0 findings, released Dec 2026). Chosen: read-excel-file, pinned 9.3.25.
1. `read-excel-file/universal-single-thread`: no workers (our CSP blocks blob: workers). Numbers come as the
   exact text in the file (`ExcelNumber`): IDs keep every digit (Excel itself keeps 15).
2. `shared/lib/preview.ts`: cellText (dates read as UTC: 20-Nov-2026, 20-Nov-2026 14:30, 09:05 for a time
   alone; TRUE/FALSE; float noise shown to 15 digits), limitRows (1000 rows, 50 columns, 20 sheets, cut), a
   small CSV reader (quotes incl. line breaks, `,` `;` tab, UTF-8 BOM else windows-1252, cells as written).
3. Not shown like Excel: % and fixed decimals (12.5% shows 0.125). Old .xls: Download. Hidden sheets show.
4. Tests: cell text, CSV edges, limits, a real .xlsx (tests/fixtures/preview.xlsx, `*.xlsx binary` in
   .gitattributes) read through the library, every package from npm. Two deliberate breaks caught.
5. Ran: tsc, lint (0 errors), npm test 222 pass. The build is checked by CI.
6. Backlog later: % and decimals like Excel (read the formats ourselves); Node 24 in the Dockerfile (Firebase
   asks for >= 24.12, warnings only); read-excel-file has one maintainer for 3 of its 7 packages.
7. Review fixes: the separator check treats a quote like parseCsv (an inch mark 2" no longer hides ";");
   a time alone in an old Mac (1904) file shows as a time; times rounded to the second; UTF-16 CSV read;
   "first 1000 rows are empty" instead of "empty" + "cut"; a note under Excel tables: no number formats,
   formula errors (#N/A) show empty (read-excel-file drops them). CI build passed: the library bundles.

## Manage employees: a link to the open page clears its search (10 Dec, `fix/users-menu-clears-search`)

Found in the live test after #43: on /admin/users with a search typed, the sidebar's "Employees" (or the "People"
tab) reset the tab to Accepted but kept the search (Next.js keeps the page open and only changes the address).
1. `shared/lib/address.ts` `isLinkToPage(click, path, origin)`: a plain click (or Enter) on a link to exactly that
   path on this site, opening in this tab (language prefix, ?query and #part ignored; /admin/users/new is not it;
   Ctrl / Cmd / Shift / Alt, other mouse buttons, target=_blank and download links don't count).
2. users/page.tsx listens for such clicks (capture) and clears the search. Back from a name still gives it back.
3. Not covered: Ctrl K quick find opening the same page keeps the search (rare; noted in the code).
4. Ran: npm test 224 pass (a deliberate break caught), tsc, lint (0 errors).

## 11 Dec: job fixes (plan A), branch fix/job-fixes
1. Take-back: a record with no outcome after `assign.ini take_back_days` (3) working days goes back to the pool
   (inside every auto-assign run, same lock). Bell the working day before (once a day, `batches.warned_on`).
   A batch with nothing left becomes "returned", so its person can get a new one. Replaces "open batches block
   people for ever".
2. Fresh first: taken-back records wait behind fresh ones and never go back to the person they came from
   (`returned_at`, `returned_from`). Migration 0049 (0048 is the tickets PR #46: whichever merges second re-points
   down_revision).
3. A returned batch no longer counts towards max_batches_per_day.
4. Approving leave no longer switches "receiving tasks" off (nothing switched it back on). People on leave don't
   check in, so auto-assign skips them anyway.
5. sla_check and board_alerts don't bell disabled people.
6. purge_deleted_files: oldest try first, a failing file goes to the back. monitoring_events_purge: 5,000 a run.

## 11 Dec: Background jobs page, step 1 (plan B1), branch feat/jobs-page-1 (on top of fix/job-fixes)
1. New permission `jobs.manage`, left out of ADMIN_BASE: nobody has it until it is given (the Super admin role gets
   it by itself). Plan F makes it a protected permission.
2. `job_settings` (migration 0050): on/off per job + how its last run went (ok / failed / timeout, result or error,
   Run now or not). No row = on. app.ini `jobs_enabled` stays the master switch.
3. The runner saves every run in its own session (a failed job's session is rolled back) and skips jobs switched off.
4. API: GET /admin/jobs, PUT /admin/jobs/{name} {enabled}, POST /admin/jobs/{name}/run (background; refused while
   the master switch or the job's area is off). Switches and Run now are in the audit log.
5. Next: B2 job settings from the portal, B3 the page.

## 11 Dec: Background jobs page, step 2 (plan B2), branch feat/jobs-page-2 (on top of feat/jobs-page-1)
DECISION (Vineet, 11 Dec), for memory.md at the next docs update: job settings can be changed from BOTH the ini
files and the portal. Order: default < ini file < portal < KJS__ env. This changes decision 56 ("config lives in
ini") for the keys below only. Reset in the portal goes back to the file's value.
1. `config_overrides` (migration 0051): section, key, value. Read at start and every 10 s by every API process
   (config_override_service.refresh_loop), and right after a save.
2. ini.py: a portal layer between the files and env (`set_portal_values`); a bad combination falls back the same way
   a bad env value does (one by one), so an impossible pair is never used. Admin > Settings shows "portal".
3. Only these keys, per job (single values; no lists, secrets, security limits or cross-file rule values): sla x3,
   assign batch_size / max_batches_per_day / work_start / work_end / take_back_days, notifications email_attempts /
   stuck_retry_minutes / admin_copy_days, breaks x2, monitoring_link auto-out x3 / keep_events_days /
   alerts_catchup_hours, site_insights keep_days / cleanup_every_hours.
4. API (jobs.manage): GET /admin/jobs/{name}/settings, PUT .../settings/{section.key} {value}, DELETE (reset).
   Same checks as the file (type, range, rules); a key the env sets is refused (409). Audit on set and reset.
5. Known limit: command-line scripts (python -m app.rollback_breaks and others) read only the ini files, not the
   portal values. Production runs one API process (Dockerfile --workers 1), so the 10 s refresh is only a safety net.
6. After a restart, jobs wait up to 120 s for the portal values (then start on the files, logged critical); deletes
   by keep days (visitor events, monitoring events, notification copies) wait until the portal values were read.

## 11 Dec: Background jobs page, step 3 (plan B3), branch feat/jobs-page-3 (on top of feat/jobs-page-2)
1. Settings › Background jobs (/admin/settings/jobs, jobs.manage; menu "Background jobs" under Reports & settings).
2. One card per job: plain-words name, what it does, on/off switch, Run now (greyed while the master switch, its
   area or the job is off), last run (ok / failed / took too long / stopped / skipped), its result or error.
3. "Settings" opens the job's settings: value, where it comes from (changed here / file / default / server), the
   allowed range; Save and Reset. Server messages are shown as they are. Auto-assign links to the Auto-assign page.
4. Staff portal look only (shared/ui: Card, Chip, Switch, Button; tokens.css colours). Not run in a browser here
   (low memory): typecheck, lint (0 errors) and npm test (225) only.

## 11 Dec: protected permissions (plan F, step 1: server), branch feat/protected-perms (on top of feat/jobs-page-3)
1. New permissions: leads.assign, leads.download (for the leads page, plan E), permissions.give_protected (a trusted
   admin). None of them in ADMIN_BASE: nobody has them until they are given.
2. Protected list (table protected_permissions, migration 0052): starts with jobs.manage, leads.assign,
   leads.download; permissions.give_protected and roles.manage are always on it. Only the super admin (roles.manage)
   sees and edits it: GET/PUT /admin/protected-permissions/{key}. Audit on every change. Read at start, every 10 s,
   and right after a change.
3. Rule: a protected permission is given OR removed only by the super admin, or a trusted admin who has it too
   (role_service.can_give_key). Checked on extras (set_permissions, approve: removals too), roles given, and the
   extras a new role wipes. permissions.give_protected: the super admin only.
4. Never senior: a protected permission doesn't count when comparing access; someone holding one you can't give is
   changed only by the super admin or a trusted admin who has it. Replaces B1's "super admin only" stopgap.
5. GET /admin/permissions now says can_give per key for the person asking (the list itself stays hidden).
6. Trusted admin = a role the super admin makes (e.g. "Main admin" = Admin + give_protected + the protected ones);
   admins can't take extras (unchanged). Next: step 2, the screens (lock on the staff screen, the super admin's list).
7. Screens (same PR): the staff permission ticks and the approval form grey out (🔒) the ones the person looking
   can't give or remove; Settings › Protected permissions (/admin/settings/protected, the super admin only) switches
   each permission on or off the list (two always on; "See and work on leads" not shown: everyone has it).

## 11 Dec: outcomes (plan C, step 1), branch feat/outcomes (on top of feat/protected-perms)
1. One outcome list on the server (app/core/outcomes.py: worked / waste), GET /employee/outcomes. The two copies
   in the frontend are gone (LeadsTable, the lead page): both read it (features/leads/outcomes.ts).
2. Leads still accept any text when closed (old values kept; nothing that works today is refused); the screens
   offer the list.
3. Imported records: new `result` (from the list; migration 0053; "call back" refused until step 2 adds dates). The free-text outcome stays as the note. A
   record with a result is never taken back.
4. Import: a row whose email (any case) or phone (same digits, or written without a code and the same last 10) is
   already a lead is skipped ("already in the system": the importer may not see that lead); a lead closed as spam or wrong number does not count. "No reply"
   sends a record back for someone else, up to assign.ini no_reply_tries, then it is closed as no reply.
5. Next: step 2 = call_back with a date (status + date, bell on the day: tasks are gone), "Make a lead", export.
   Known limits (agreed: not crucial): a foreign number written with "(0)" (e.g. +44 (0) 20...) and a cell with
   two numbers are not matched to a lead; "no reply" avoids only the last person, not everyone who tried.
   Also a known limit: phones are compared as 10-digit national numbers (India-like). Countries with other lengths
   (UAE 9, Singapore 8) can miss a match or, rarely, match wrongly; a country-code table would be needed.
   Accepted (Vineet's rule: fix crucial only): an importer (assign.manage) can tell a row matched something already
   in the system (leads included); the reason is neutral ("already in the system"), not "a lead of X".
   Phone matching stops here (agreed limits above): numbers shorter than 10 digits and national lengths other
   than 10 are best-effort; the import never deletes anything, a missed match only means one extra call.

## C step 2a: call back with a date (feat/outcomes-2)
- "Call back" needs a day (tomorrow .. assign.ini call_back_max_days, default 30). Record status call_back, keeps
  its batch_id; the batch no longer waits for it (counts as worked).
- On the day the auto-assign run (take_back) rings one bell per person. Still no outcome take_back_days working
  days after the day (leave + holidays skipped): back to the pool, note kept in notes.
- A call-back in a finished batch can still get any result or a new day; never back to "to do".
- Someone leaving (return_open_batch): their call-backs go back to the pool too.
- My batches page: result picker (one outcome list), date for call back, "Call back today" and "coming up" lists.
- Migration 0054.

## C step 2b: Make a lead + Excel of records (feat/outcomes-3)
- "Make a lead" (leads.view): a record with a worked result (someone answered) and a phone becomes an internal
  lead of the person who has it; buyer_records.lead_id (migration 0055) stops a second one.
- Excel of records on the Auto-assign page: assign.manage AND leads.download (protected). Filters: result (any /
  none yet / one), status, category, person, file, finished from-to. Every cell text (no formulas). Over
  assign.ini export_max_rows (20000) = refused with the count. Audit row "records.exported".
- Not done (later, not crucial): review "important" items from #65 that were extras are already in; going forward
  only crucial/data-loss items get fixed.
- Later (not crucial, from review): "Make a lead" on the screen only reaches the newest 10 batches (my_batches
  window); older worked records need the New lead form or a paged "worked, not a lead" list (fits plan E).

## D: every batch is a ticket (feat/assign-tickets)
- run() raises a work ticket per batch (ticket_service.work_ticket, source "batch", Low = the least urgent
  non-P1 severity, first project, type Task), assigned to the person. No customer details in it.
- The job has no person: create_ticket / tell / work_ticket now take user None (created_by NULL, events
  detail.system). Touches Nishita's ticket_service: only the None path, her callers unchanged. Tell her.
- batches.ticket_id (migration 0056). ticket_service.close_work moves it to the first finished status when the
  batch ends: all worked (update_record), taken back (take_back), person left (return_open_batch).
- Empty ticket lists: the batch is still given, ticket_id NULL.
- Later (review of #69, not crucial): batch tickets run on the Low SLA clock, so "late" alerts come before the
  3-day take-back (Vineet: keep as is; a "Leads" severity can fix it from Ticket settings); a new batch sends two
  bells (batch + ticket); if every severity is P1, each batch would raise a P1 alert.

## E1: leads page backend (feat/leads-hub-1)
- /admin/leads-hub (leads.assign): one list = UNION ALL of leads + buyer_records (records only if Auto-assign is
  visible to you). Filters: kind, state (unassigned/assigned/closed), result ("" = none), category, country (case
  and spaces ignored; free text so "UAE" vs "United Arab Emirates" still differ), person, search, dates, order.
- /assign: keys ("lead:N"/"record:N") in the picked order + people (count each, or none = even turn by turn).
  Only unused rows (unassigned, open, no outcome) are given; the rest skipped and counted (Vineet: option 1).
  Refused: inactive, on leave today, no leads.view. Same advisory lock as auto-assign; people then rows, id order.
  Records go into the person's open batch (or a new one). One ticket per person (source "assignment") +
  assignment_items; closes when nothing is still open with them (record worked / lead closed / moved / taken back).
- Enquiries given here: still "new" after take_back_days working days -> unassigned again (job leads_take_back),
  bell the working day before. A hand-over by the old assign button stops that clock.
- /export (leads.assign + leads.download, NO PIN yet: Vineet 12 Dec, later). Text-only cells, row cap, audit row.
- Migration 0057 (assignment_items, leads.handed_at, leads.handed_warned_on).
- Data: list/export read only; assign/take-back change only who holds a row (audit + ticket for each).
- Later (review of #71, not crucial): an assignment ticket closes at the next leads_take_back sweep (job hours),
  not at once, when its lead is handed over by hand / made a lead / its record taken back / its person disabled.
  If that job is switched off, those tickets stay open (no data lost).

## E2: leads page screen (feat/leads-hub-2)
- Leads › All leads tab (/admin/leads-hub, leads.assign). State chips, filters (kind, result, category, country,
  person, order, dates, search), table with ticks, pager. Panel: Latest / Oldest N unassigned of the filters, or
  ticked rows; people with a number each (empty = even); on-leave people greyed. Download button with
  leads.download (no PIN yet). GET /admin/leads-hub/people for the picker.
- Later (review of #72, not crucial): Previous steps by the last page's size; Added shows the UTC day; "How many"
  max 500 is fixed (server: leads.ini assign_max); a pill can say unassigned for a lead with an outcome; the
  download has no time limit; the "With" filter lists only active people with leads.view.
- Later (review 3 of #72): Ticked preview split counts rows the server will skip; a nonsense date (year 99999)
  shows the error page until a reload (backend _dates should refuse years out of range with 422); download
  button shows when total > download_max_rows.

## E3: auto-assign preview with one-run changes (feat/leads-hub-3)
- Auto-assign page: Preview opens the saved list as an editable copy (untick, add someone, categories, how many).
  POST /assign/preview and POST /assign/run take {people: [{user_id, categories, size}]} for THIS run only;
  nothing saved; audit row "batches.assigned" carries one_run. Without a body, Run now = the saved list as before.
- Someone added must be active, able to open My batches, not on leave, no open batch, under max per day
  (checked in / receiving tasks are the admin's call for a one-run add).
