# Session notes (Nishita)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Tickets (Tasks & Track became a ticketing tool), 11 Dec

Spec: the prototype artifact. Eight PRs, stacked; merge in this order: #46 → #47 → #48 → #50 → #52 → #53 → #56 →
#57 → the step 8 PR. Each was code-reviewed until no crucial finding was left.

- **What it is**: everyone sees every ticket; anyone raises, takes, changes status, comments, adds files and links.
  Every change asks "Why?" (Activity + audit). Only the super admin (`tickets.manage`) edits the settings and deletes
  tickets (soft). Module switch `tickets` in modules.ini; limits in `config/tickets.ini`.
- **Settings live in the database** (one `ticket_settings` row, `version` for "someone saved meanwhile"), changed on
  Settings › Ticket settings with no deploy: renamed words, statuses (Finished), severities (SLA hours, P1), types,
  projects + sub projects, prefix, hidden tabs, auto-assign, P1 people, Report a problem values and people. A value
  tickets use can't be removed or change Finished (409, lists which). Saved names pass unchanged even if a limit in
  tickets.ini is lowered later.
- **SLA** counts every hour. The resolution clock starts at `sla_from` (raise, reopen, or a stricter severity, but a
  more urgent ticket never gets more time). The list ("breached") and the job use the same deadline.
- **Job `ticket_watch`** (any time, needs the jobs switched on, PR #45): auto-assign after N minutes unassigned to the
  person with the fewest open tickets (not someone taken off it, not the raiser unless alone, only `is_available`;
  nights/Sundays/holidays only P1); escalation once per deadline to assignees + their managers (else the raiser's
  manager, else admins). P1 alert: every admin + the picked people, once per incident.
- **Report a problem** raises a ticket (tickets on), screenshot on the ticket; bells/emails of report tickets never
  carry the title or text. Settings that can't make a ticket → saved as a complaint (never lost). Complaints is out
  of the menu; the page still works at /admin/complaints.
- **Old tasks** are not shown anywhere (agreed): a lead's Task tab raises a ticket (only the lead number in it);
  Today's tiles count tickets. Not done: the order-board and monitoring jobs still make automatic tasks nobody sees.

**After merging: run `alembic upgrade head`** (0048_tickets, 0048a_ticket_sla_from).
**Migration clash to sort out**: open PRs #49 → #51 → #55 have 0049 → 0050 → 0051 with 0049 after 0047, and 0048
is also after 0047: whichever set merges second points its first migration's `down_revision` at the other's last.

Learned: race tests found two deadlocks (take vs change; linking a pair) - fixed by always locking in the same order.
Postgres `now()` is the transaction's start time, not the moment of the write.
