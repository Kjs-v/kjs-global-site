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
