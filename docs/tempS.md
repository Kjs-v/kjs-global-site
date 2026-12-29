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

## Tickets list redesign (13 Dec 2026, branch feat/tickets-list, on top of feat/portal-theme)
- Built from the agreed prototype (v2 artifact). List: quick-filter cards, status tabs with All, search, From / To
  as calendar buttons, one Filters button, active filters as chips, no Title column (title on row hover and in the
  open button's name), Response SLA and Resolution SLA columns, assignees as two-letter circles, open arrow per row.
- "New" status removed (decided 13 Dec): migration 0060 moves New tickets to Open and takes New out of the saved
  settings (adds Open if a super admin had removed it). History rows keep "New". New tickets now start Open.
- Kept for now: the row's "Take it" button (Step 3 adds "Assign to me" in the panel). The Past SLA card only
  counts: the list API has no "past SLA" filter (not in this step's plan).
- Tests: backend/tests/test_ticket_no_new.py (migration, allowed and odd cases); lib.test.mjs (initials, spanText,
  slaCell). About 20 older tests changed "New" to "Open".
- Not done: a look in a browser.
- Edge and breaking tests after the 2 PRs: backend/tests/test_edges_theme_tickets.py (30 cases: 20 saves at once,
  half-bad body, role in the body, no CSRF header, broken JSON, huge value, forced New, odd list filters, SQL-ish
  search, bad pages and dates) and more lib.test.mjs cases. Checked they bite: breaking the migration and the
  bad-date guard on purpose made 8 backend and 1 frontend test fail.

## Ticket panel redesign (13 Dec 2026, branch feat/tickets-panel, on top of feat/tickets-list)
- From the prototype: slides in from the right and back out, page blurred behind; width from config/tickets.ini
  (panel_width 70, panel_width_min 40, panel_width_max 95; refused when out of order), dragged on the left edge or
  arrow keys, kept in this browser; full-width button; phones full width. Navy top: number, status as one button
  (menu), title. Tabs under it. Details: description, "Assigned to" (circles, remove, add, Assign to me),
  Details card (severity, type, project, sub project, Escalated switch). Footer: Delete and Done. Info boxes gone.
- The list's "Take it" button is gone ("Assign to me" in the panel, the same /take with a reason).
- Tests: backend/tests/test_ticket_panel_width.py (limits, live, 9 refused values, equal widths);
  lib.test.mjs (panelWidths, clampWidth, widthAt).
- Not done: a look in a browser.

## On hold pauses the SLA (14 Dec 2026, branch fix/ticket-sla-hold-pause)
- From a Report a problem on Tasks & Track: the timer didn't stop On hold. Agreed: resolution SLA pauses, display
  unchanged, tickets only, pause starts from today (no time back for holds before the migration).
- Statuses get a "Pauses SLA" tick (On hold, Waiting for reply on); first status can't pause, a finished one drops it,
  can't flip while tickets use it. tickets.sla_paused_at = on hold since; leaving keeps paused_since on the status row
  so clock() gives the time back. Already late when put on hold: stays late. Leaving Open = responded (anyone).
- Migration 0061: column, flags on the saved settings, tickets on hold now pause from now, open tickets that left Open
  get first_response_at. Tests: backend/tests/test_tickets_sla_pause.py (11).
- Review fixes: decimal SLA hours in the migration (cast), a severity change on hold splits the pause (counts from
  then, no jump), auto-close from On hold gives the hold time back, a late ticket on hold pauses once on time.

## Ticket panel: full screen, comment count, no width text (14 Dec 2026, branch fix/ticket-panel-overlay-comment-count)
- The panel is drawn into <body> (createPortal, z-50): the page's slide-in animation (a transform) had trapped it
  below the top bar, so the top bar stayed sharp. Now the blur covers the whole screen.
- Comments tab shows a yellow count (portal-gold), every comment on the ticket, hidden at 0. Backend:
  ticket_comment_service.count(); GET /tickets/{id} sends comment_count. tickets.py may not grow (file-size
  allow-list), so the comment above can_decide_files went (same text is in tickets.ts).
- Removed the "N of 100 wide · drag the left edge to resize" text; dragging the edge still works.
- Tests: test_ticket_counts_its_comments_for_the_tab_badge; 83 backend + 260 frontend pass.
- Not done: a look in a browser (no dev database on this laptop).

## Ticket reply rule and closed tickets last (15 Dec 2026, branch fix/ticket-reply-and-closed-last)
- Problem: ticket id-22 was still Open, nobody had replied, yet Response SLA said "Met on time". Any action by
  someone other than the raiser counted as the reply (Assign to me, adding people, changing severity).
- Decided (Nishita, 15 Dec): the reply is leaving Open (anyone, the raiser too: someone who raised a ticket for
  themselves is the only one who updates it) or a comment by someone other than the raiser. Assigning and changing
  severity / type / project never count. Old tickets showing the wrong "Met on time" are fixed by hand (no migration).
- Closed tickets (a "done" status) always come after the open ones in the list, whatever the sort.
- Split (400-line rule): backend `ticket_service.py` 882 -> 308 lines, plus `ticket_list_service.py` (list, closed
  last), `ticket_change_service.py` (Assign to me, edit, delete, Activity) and `ticket_work_service.py` (tickets
  that boards, leads, tasks and Report a problem raise). The route file `tickets.py` 437 -> 373: the Links /
  link chat / Sub-tickets routes moved to `endpoints/ticket_links.py`. Both taken off `scripts/file-size-allow.txt`.
  Other files only had their import lines changed.
- Tests: test_tickets_list.py (closed last with 3 sorts and a closed-only filter), test_tickets_changes.py (Assign to
  me / severity / adding people is not a reply; leaving Open is; the raiser's own comment isn't, their status change
  is).
- Review fix (15 Dec): the reply was "left the list's first status"; after a super admin reorders the statuses, old
  tickets sit in a status that is no longer first and moving them never counted. Now any status change counts
  (closing too: it always asks why), once (`ticket_pause_service.left_first`). Test: statuses reordered, an old Open
  ticket moved -> counts.
- Overlap with open PR #146 (fix/ticket-comments-and-upload): both touch endpoints/tickets.py imports, router.py,
  ticket_comment_service.py and this file. Small conflicts for whichever merges second.
- Not done: a look in a browser.
## Sidebar heading opens its first page (15 Dec 2026, branch feat/sidebar-heading-first-page)
- Step 1 of 6 (sidebar headings → draft saving → "Leave anyway?" → forms in 3 PRs).
- The group name is now a link to the group's first page this person may open (nav.ts firstPage(), from navFor,
  so permissions and switched-off areas count) and opens that group. The arrow (⌄) only opens / closes.
- Test: permissions.test.mjs "sidebar heading: goes to the first page…".
- Not done: a look in a browser (no dev database on this laptop).

## Form drafts: the shared helper (15 Dec 2026, branch feat/form-drafts, on top of feat/sidebar-heading-first-page)
- Step 2 of 6. config/portal.ini draft_hours = 8 (1 to 72), sent in /auth/me as draft_hours.
- frontend shared/lib/drafts.ts (plain rules, tested) + shared/lib/useDraft.ts (the hook forms call) +
  shared/ui/DraftNote.tsx ("Draft restored · Discard"). One draft per person and form (kjs_draft:<id>:<form>).
  Never kept: password / pin / otp / cvv / card number / token / upi fields (whole words) and picked files.
  Log out clears every draft in the browser. Edit forms: name with the record id, ready: false until loaded.
- Not used by any form yet (steps 4-6). The mailing page keeps its own older draft (features/mailing/useDraft.ts).
- Tests: backend test_portal_drafts.py; frontend forms.test.mjs (drafts part). The hook itself has no test
  (no React test setup); checked by hand in steps 4-6.

## "Leave anyway?" (15 Dec 2026, branch feat/leave-warning, on top of feat/form-drafts)
- Step 3 of 6. shared/lib/leave-guard.ts: forms with unsaved typing (useDraft's dirty) mark themselves; a click on
  any link that leaves the page (sidebar, heading, menus, links in pages; caught once in PortalShell, capture phase)
  and Quick Find ask "You have unsaved changes. Leave anyway?". Closing / reloading the tab: the browser's own warning.
- Not asked: new tab (Ctrl / ⌘ / Shift / middle click), target=_blank, downloads, other sites, same page (#).
  Not caught: the browser Back button (the draft covers it). Log out keeps its own "See you soon" popup.
- Tests: forms.test.mjs (leave guard part).

## Drafts on lead and ticket forms (15 Dec 2026, branch feat/drafts-leads-tickets, on top of feat/leave-warning)
- Step 4 of 6. About half the portal forms read their fields from the page (new FormData), not React state, so
  useDraft can't see them: new shared/lib/useFormDraft.ts does the same for those (fields by name, else id;
  never passwords, files or hidden fields; puts values back so React hears it). Agreed with Nishita, 15 Dec.
- Leads: Add lead (waits for the category list; filled from a file = counts as typed), lead notes (contact page
  and the leads list). Tickets: new ticket / sub-ticket, comments, links + link chat, the "Why?" reason box,
  editing title / description. Each clears its draft when sent or cancelled.
- useDraft fix: an edit form closed and opened again reads its record afresh.
- Not done: editing an existing comment (inline). Not checked in a browser (no dev database on this laptop).

## Drafts on admin forms (15 Dec 2026, branch feat/drafts-admin, on top of feat/drafts-leads-tickets)
- Step 5 of 6. Users (new + edit; never the Admin access tick or the photo; a restored phone redraws the phone box),
  products (add + edit, waits for the categories), holidays, new order board (Close form forgets it, like Cancel:
  useForgetDraft in useDraft.ts).
- Not drafted: auto-assign's import (a file and one list: files are never kept), the run size boxes.
- Not checked in a browser.

## Drafts on the remaining portal forms (15 Dec 2026, branch feat/drafts-rest, on top of feat/drafts-admin)
- Step 6 of 6. Attendance (leave, missed punch; FormModal passes a form ref), website admin (hero number,
  partner logos, activity lines), website builder packs, new chat, Report a problem (while open), my profile
  details. Each clears its draft when sent or closed.
- Never drafted: the profile's password form, login / forgot password, the mailing PIN box, the public website's
  forms (enquiry, partner), search / filter boxes (monitoring), the mailing compose (has its own draft).
- Known small gaps (reviews): the phone's country code is not kept (only the number); Add lead's Discard after a
  file fill leaves the "Filled from the file" note; Back button isn't asked (the draft covers it); log out clears
  drafts without asking.
- Not checked in a browser.
## Review fixes on #149 (16 Dec 2026)
- A "who am I" answer starts drafts from when it was SENT (startDrafts(sentAt)), so a slow answer to a question asked
  before a log out in another tab can't switch drafts back on.
- Another person logged in on this browser while a tab stayed open: the portal content restarts (key={me.id}), so the
  last person's half-typed form is never kept as the new person's draft.
- Tests: drafts-safety.test.mjs (two new cases).

## Review fix on #151 (16 Dec 2026), for #152
- useFormDraft: a check waiting after a reset is dropped once that form is gone (`live` flag), so it can't keep the
  old fields as another record's draft. Test: drafts-safety.test.mjs (source check; no React test setup).

## Review fixes on #152 (16 Dec 2026)
- Products: no form.reset() after an edit is saved (the key change already draws a fresh form); the reset put the old
  values back as the product's draft, so "Draft restored" undid the edit. With the #151 `live` fix as a second guard.
- Edit user: <UserForm key={user.id}> so another user's page never keeps the last user's fields (safety; Next
  remounts the page anyway).
- Tests: drafts-safety.test.mjs (source checks). Not checked in a browser (no dev database on this laptop).
## Ticket comments badge, footer text, files on new ticket (15 Dec 2026, branch fix/ticket-comments-and-upload)
- Comments badge = new comments from others since I last opened the tab (was: every comment). New table
  ticket_comment_reads (migration 0066), ticket_comment_service.unread_count/mark_seen, GET /tickets/{id} sends
  unread_comments (comment_count is gone), POST /tickets/{id}/comments/seen when the tab opens. Own comments never
  count. Existing comments count as new once after the migration.
- Comment routes moved to endpoints/ticket_comments.py (same /tickets address and area): tickets.py was over its
  size limit. tickets.py is now 383 lines, so it left scripts/file-size-allow.txt.
- Removed "Every change is saved with its reason" next to Done.
- New ticket form: file picker; files upload after the ticket is raised (uploadFiles, like AddLead). A failed file
  keeps the ticket and names the file; closing then still opens the new ticket.
- Tests: backend/tests/test_ticket_comment_reads.py (5); 264 ticket backend tests pass. Not done: a look in a browser.
- Review fix (#146 item 16, badge came back for read comments): POST .../comments/seen now takes {upto}, the newest
  comment id the tab showed (Comments.tsx onSeen after every list load); the server marks only this ticket's
  comments up to it, never backwards. The panel ignores a count loaded before "seen" or while on the Comments tab.
  Tests: 8 in test_ticket_comment_reads.py.
- Review fix (#146): the New ticket ✕ is disabled while raising/uploading and quit() does nothing while busy, so a
  failed upload is always shown (Escape and Cancel already waited).
- Review fixes (#146, must-fix list):
  1. Badge never a guessed 0: POST .../comments/seen returns {unread_comments} (the real count after marking);
     the panel takes the count from the newest request sent (tickets.ts newest()), an older answer arriving late
     is ignored. A failed comment list sends no "seen", so the badge stays right.
  2. Migration 0066 marks every existing comment seen for every user (MARK_OLD_SEEN), so old tickets don't jump.
  3. Files tab hidden in ticket settings: New ticket shows no file picker, and the server refuses new ticket files
     (file_service "write"); reading existing ones still works. Tests: test_ticket_files_hidden_tab.py (2).
- Review fix (#146): someone who joins after the release saw every old comment as new. unread_count: with no
  "seen" record for the ticket, only comments written after the person's account was made (users.created_at, not
  joined_on: that date can be set in the past or be empty) count. Test: a new user sees 0, then 1 for a newer one.

## Chat outer box redesign (21 Dec 2026, branch feat/chat-outer-box)
- Styling only, frontend only: no backend, API, config or package change. Mockup: claude.ai design canvas "Chat outer box redesign".
- Colours: --chat-* in shared/ui/tokens.css (light + dark values), used by the .chat-* classes in app/globals.css.
- ChatPage: from md up the box is rounder with a deeper shadow; the list and the chat are two inset panels (padding
  inside the same height, so the height sums are unchanged). Phone: full width as before.
- ChatList: tinted panel, bigger heading, gold + button, active row white with a gold edge. Unread badge stays red.
- Avatar (ChatIcon): channels, groups and the bot get a navy rounded square with gold.
- MessagePane: taller header, "People (n)" as a bordered button with an icon, dotted message background, date pill.
- MessageRow: bubbles, mine right in gold, others left in white; an @mention of me = gold ring (not a fill).
  Hover bar on the free side (left of mine); Reactions' menus open to the right for mine (ReactButton openTo).
- Composer: one rounded bar (attach, text, emoji, send inside), gold ring on focus, round gold send arrow
  ("Uploading…" still shows). Text 16 px on phones (no iPhone zoom).
- Left out (separate tasks): All/Unread/Channels filters, search in a chat, online count.
- Run: tsc, npm test (321 pass), npm run build, eslint (same 9 old warnings in chat, none new).
  Not run: a look in a browser (no local backend on this machine).
## Private label page speed (21 Dec 2026, branch fix/private-label-speed)
- Report: /private-label "too slow, almost stops loading". Server is fine (HTML in ~0.15 s, ~0.5 MB in all); the
  3D label demo overworks the browser. Chrome: a key press took 361 ms (87 ms our code + 274 ms getting the frame
  out, i.e. big label canvases going to the GPU).
- LabelDemo3D.tsx: ART_SCALE = 0.5. label-art still draws at ART_SIZE (it uses fixed pixel sizes: drawn straight
  into a smaller canvas the stick pack would be cut off), on one spare full-size canvas, then shrunk into the
  pack's canvas. A quarter of the pixels go to the GPU on every label change.
- LabelDemo.tsx: TYPE_WAIT_MS = 300. The labels follow the brand box once typing pauses (drawnBrand); the box,
  the aria-label and "Send this idea" still use brand.
- Measured (same script, same laptop; local = production build): typing 600 ms per key live → 88 ms; page
  opening blocked 1,405 ms live (worst frame 1.36 s) → 267 ms (worst 0.32 s). Labels checked by eye, front and back.
- Not done (plan step "only if still slow"): jar lid as one InstancedMesh, pixel ratio cap, wipe at 30 a second.
- Open: the two numbers sit at the top of the files like WIPE_MS / RESTORE_MS, not in config/*.ini.
- Not run: a check on a real phone.
## × on pages opened from options, part 1: Attendance (22 Dec 2026, branch feat/close-x-attendance)
- Ask: every page or view opened from another page's options gets a × at the top right (not a "Back" button).
  Prototype agreed first (claude.ai artifact "Portal back button prototype").
- New shared/ui/CloseBar.tsx: title left, round × right, every screen size. × uses useLeaveRouter ("Leave anyway?").
- Attendance: the open view is in the address (?view=leaves; features/attendance/view-names.ts, parseView). Every
  view but the week list (4 bottom sections + Tabular/Calendar/Overtime) shows CloseBar; × goes to the week list.
  Opening a view pushes a history step, so the phone's back button closes it.
- Meetings (a tab of Attendance): CloseBar, × goes to /employee/attendance.
- One × per page: CloseFrom's div has data-closefrom, CloseBar has data-closebar; globals.css hides CloseFrom
  when both are on the page.
- Kept: clicking an open bottom-bar section again still goes back to the week.
- Part 2 (next PR): Roles, Background jobs, Protected permissions, New/Edit user, All approvals on phones.
- Not run: a look in a browser (no local backend on this machine).
## × on pages opened from options, part 2: other pages (22 Dec 2026, branch feat/close-x-pages, on part 1)
- Roles and Background jobs: CloseBar, × to Manage settings (the "Config files" button is gone). Protected
  permissions: × to Roles (the "Roles" button is gone).
- New user / Edit user: CloseBar replaces the "Users ›" breadcrumb, × to Users. UserForm's useDraft marks it unsaved,
  so × asks "Leave anyway?" first.
- CloseFrom (All approvals, Profile, Monitoring, any ?from= page): × now on every screen size (was computer only),
  44px and white like CloseBar.
- CloseBar: heading styled like PageTitle; only the × is hidden when printing, the title prints.
- Not run: a look in a browser (no local backend on this machine).
- Review fixes (22 Dec): CloseBar × prefers a safe ?from= over backTo, and asks "Leave anyway?" for in-page views
  too; attendance keeps other address values and steps back (router.back) when closing a view it opened.
  Settings pages' × uses nav.ts backTarget (Manage settings, or the start page without staff.approve); Protected
  permissions goes to Manage settings (nothing links to it from Roles). Edit links in All approvals and the
  dashboard staff table carry ?from=, so Edit user's × goes back there.
- Second review fixes (22 Dec): attendance remembers the address it pushed (`opened`) and steps back only from
  there; Meetings' × goes to Today when attendance is off; CloseBar `canOpen` (nav.ts mayOpen) skips a ?from= page
  the person may not open (Settings and Users pages pass it).
## Simple permissions list, part 1 (23 Dec 2026, branch feat/simple-permissions)
- The 34 ticks now show in 8 areas with short names; one area opens at a time, a closed one says what is on.
  Used on a person's page (PermissionsBox) and when approving a sign-up (ApproveCard: approvals inbox, Admin overview).
- New: features/roles/PermissionList.tsx (shows ticks only; the page keeps them), and in roles.ts PERMISSION_AREAS,
  permissionAreas, personTick. No backend change.
- A new permission needs a short name in PERMISSION_AREAS: a test reads permissions.py and fails without one (on
  screen it would still show, under "Other").
- Fixed: Ticket settings, Office TV and Manage roles could be ticked for one person, then the server refused the save.
  Now greyed, "only through a role".
- Checked in Chrome with fake data (temporary page, deleted): clicks, Save, Undo, Approve, Light, Dark, phone width.
- Not run: with a real backend and login (none on this machine).
- Part 2 (next PR): the same areas in Settings > Roles and Protected permissions.
## Simple permission labels in the staff table (23 Dec 2026, branch feat/staff-table-permissions)
- Admin overview > Staff: the Permissions column shows one label per area ("Leads 1/4"); a click opens what is inside
  (has it / no access), one at a time in the whole table. View only; Edit still changes them.
- New: features/dashboard/PermissionLabels.tsx, and heldAreas in roles.ts. No backend change.
- What the role gives now comes with each person (role_permissions), not from /admin/roles: if that list doesn't
  load, the table must not say "no access" wrongly.
- Checked in Chrome with made-up staff: clicks, Light, Dark, narrow width. Not run: a real backend and login.
## Holidays from a file (26 Dec 2026, branch feat/holiday-upload)
- Holidays page: "Upload file" (Excel .xlsx or CSV, columns Date and Name) -> preview of every row -> "Add N holidays".
  Good rows are saved together, all or none; the others are skipped with a reason. Download sample link.
- Decided (Nishita, 26 Dec): past dates are allowed with a warning; a date already saved keeps its name (row skipped).
- Dates are read day first (05/06/2026 = 5 June); real Excel dates and "5 Jun 2026" work too. A title above the column
  names is fine. A "Day" column (Friday) is ignored.
- Backend: services/holiday_import.py, endpoints/holiday_import.py (POST /admin/holidays/import/preview and /import, both
  calendar.edit), config/holidays.ini (2 MB, 200 rows). calendar_service.put_holiday = one holiday without the commit, so
  a file gives leave back exactly as adding by hand does.
- services/sheet_file.py: the Excel / CSV reading moved out of lead_reader.py, now shared. Buyer import not touched.
- Name limit on the page 120 -> 100 (the server's limit). No migration, no new package.
- Server: config/holidays.ini is new; without it the same defaults are used.
- Tests: backend/tests/test_holiday_import.py, frontend/tests/holiday-file.test.mjs. Looked at in a browser with a local
  test database (computer and phone width).
- Known: someone on leave over 3 uploaded holidays gets 3 notifications; a wrong upload is removed one by one.

## Holiday upload: review fixes (26 Dec 2026, branch fix/holiday-upload-followups)
- CSV with ";" or tabs and a title line above the column names was refused. sheet_file.py: when the separator can't be
  detected, the one on the most lines is used (also for lead files, same reader).
- nginx: /api/v1/admin/holidays/import/preview may take 11 MB (was 1 MB, while holidays.ini allows 2, at most 10).
  Server: deploy/nginx/default.conf must be copied and nginx reloaded.
- Saving a file locks every approved leave it touches first (leave/changes.py lock_for_holidays), so a leave cancelled at
  that moment can't deadlock with it.
- Holidays page: a late answer for another year is dropped.
## On hold shows the response as met (26 Dec 2026, branch fix/ticket-hold-response-met)
- From Report a problem id-50. Decided: while a ticket is on hold (any status ticked Pauses SLA) Response shows
  "Met on time", even if it was already late. When the hold ends the real result shows again.
- Display only: the server sends on_hold, ticketSla (tickets.ts) decides the words. first_response_at is not touched.
- Resolution is unchanged (late stays late). The support screen's replied-on-time percent keeps the real times.
- No migration, setting or package.

## Announcements to all staff, PR 1 (29 Dec 2026, branch feat/announcements)
- Admin > Announcements: title, message, "Just read" or an "I have read this" button, email tick, preview, Send. Below:
  the past ones, how many have read each, and who has not.
- Decided (Nishita, 29 Dec): the super admin sends and gives the permission to others; bell and email; names are shown
  to the sender; people who join later don't see old ones.
- New permission announcements.send: protected, given person by person, in no role but Super admin.
- The email and the bell have only the title and a link: "read" means opened in the portal. The sender is not counted.
- Never twice: the page makes one send_key per message. Can't be edited or taken back.
- Migration 0084 (announcements, announcement_people). config/announcements.ini is new; modules.ini: announcements = on.
- No new package. PR 2 (later): Yes / No, choices, text answers, remind, close.
