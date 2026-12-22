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
