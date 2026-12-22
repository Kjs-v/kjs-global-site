# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Still open after the KJS Bot fold (15 Dec)

Not folded: these are steps to do, not facts yet.

1. Check by eye on the dev site (the backend tests of #132-#138 ran only in CI): two browsers, tag someone whose
   portal tab is hidden (chime within 60 s, title blinks, bell shakes); open the KJS Bot chat, try /help and an
   Approve on a test leave request.
2. On the server: `alembic upgrade head` (0064, 0065) and copy `config/reminders.ini`, `config/bot.ini`, the new
   `modules.ini` and `notifications.ini` lines.
3. Decide on the 12 old branches on GitHub that never had a PR (docs/code-review, feat/monitoring-extension, ...).
4. Make the Kjs-v repos private (deploy keys first).


## Tasks & Track: list changes + one assignee (17 Dec, #173, #174 and the phone PR)

Facts to fold into kb.md / memory.md after the three merge:
1. List: Severity, Type, Project, Assignee drop-downs and an Escalated on/off button (no "Not escalated" any
   more); no Filters pop-up. Columns: Ticket, Title, Status, Severity, Project, Assignee, Response SLA,
   Resolution SLA (Type and Created gone). 20 a page (in `tickets.ts`, not config). Opens by number, newest
   first; Ticket, Response SLA and Resolution SLA headers sort (SLA: soonest first; Response SLA puts tickets
   already answered after the ones still waiting). Phones (below md): cards, status tabs and drop-downs scroll.
2. One assignee per ticket (`tickets.assignee_id`, migration 0072), or none. Everyone else linked is a member
   (table `ticket_assignees`, now = members; the assignee is a member too). Switch-over: the first ACTIVE person
   assigned became the assignee. Report a problem: members only. Board step: the head is the assignee.
3. Assignee only: Mine, the Assignee filter, auto-assign, bot, daily summary, TV. Assignee + members: comment
   and status bells. Due reminders and late alerts: the assignee, else the active members. Auto-assign skips a
   ticket that never had an assignee but has active members (Report a problem); one someone unassigned is still
   handed out (they stay a member). A head-only change on a step doesn't move its open tickets.

Later (reviews, not crucial, not fixed):
- Removing a person from the whole board: their tickets go to the next step person, not the head.
- Late alert with no assignee tells every member's manager, not the reporter's manager.
- Phones have no way to change the sort (no column headers on the cards); a Sort drop-down later.
- Auto-assign "never had an assignee" reads only `assignee` events: a ticket whose assignee's user row was deleted
  (FK sets NULL, no event) would be skipped forever. Rare (people are disabled, not deleted).
- Auto-assign re-checks only the assignee after locking a ticket, not the members-only rule (a race of a moment).
- Not checked in a browser yet: list at 1440 / 1280 / 1024 px (menu open and closed), phone at 360 px, the
  ticket panel's Assignee / Members and the New ticket form.

After merging: `alembic upgrade head` on the server (0072).


## Add a lead: no field is a must (22 Dec)

1. A lead staff type in or import needs any 2 of its 9 fields (`leads.ini` `min_fields`), not a name and phone.
   Files and Extra Info don't count. A typed phone or email must still be valid. Website, Koko and partner forms
   are unchanged; "Make a lead" from a record still needs a phone.
2. No name: screens, bells, tickets and the bot use `Lead.display_name` (company, "Phone ending 3210", email,
   "No name"). The Excel download keeps the name as typed (empty).
3. Known limit: with no phone and no email a lead can't be matched to its buyer, so the same buyer added twice
   stays two buyers.
4. On the server: copy the new `min_fields` line of `config/leads.ini` (without it the default, 2, is used).
   No migration.


## HR fixes by permission, and the Leave Management System (22 Dec, #185 to #195)

Merge in number order. #186 and #187 (My batches, My order boards) are a branch of their own; the rest are stacked.

Facts to fold in after the merge:
1. Half day leave works end to end (session picked, 0.5 counted). Approved half day and never came = 0.5 leave + 0.5
   absent.
2. My batches and My order boards show by permission. The team attendance report shows on screen first; the Excel needs
   `attendance.download` (new).
3. Leave has two steps: the manager (`users.reporting_to`), then HR (`leave.approve_hr`). No manager = straight to HR.
   One person who is both decides once. Admins may approve their own leave for now (Vineet, to change later).
4. Tables: `leave_types`, `leave_policies`, `leave_ledger` (rows are only ever added; the balance is their sum),
   `leave_balance_locks`, `leave_settings`, `leave_approvals`, `leave_days`. Migrations 0073 to 0077.
5. Too few days never stop a request: HR splits the rest into unpaid and advance. An advance takes the balance below 0
   and the next credits fill it.
6. Permissions: `leave.approve_hr`, `leave.manage` (types, policies, go-live, runs), `leave.adjust` (days by hand).
7. Switch: `leave` in `modules.ini`. `off` = as before; `admin` = HR's page works, staff see no balance; `on` = all.
   It needs `attendance`. Settings: `config/leave.ini`.
8. Documents and reasons may be medical: only the employee, who decides, and HR. Never in bells, bot, log or reports.
9. Job `leave_credits` gives, carries and ends days. Each credit has its own key, so running twice gives nothing twice.

To do when it goes live, in order:
1. `alembic upgrade head`; copy `config/leave.ini` and the new `modules.ini`, `bot.ini`, `reminders.ini` lines.
2. `leave = admin`. HR checks everyone's joining date and manager, sets a policy per type, picks a go-live date ahead.
3. On that day: Leave > Giving days, look at the preview and the last run. Then `leave = on`.

Known limits: leave asked for before go-live never touches a balance. Leave asked for in a new leave year before its
days are given counts as short. A changed entitlement counts from the next period. No probation. Encashment is a record
only. Not checked in a browser yet.
