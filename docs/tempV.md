# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Still open after the folds of 15 and 22 Dec

Not folded: these are steps to do, not facts yet.

1. Check by eye on the dev site (the backend tests of #132-#138 ran only in CI): two browsers, tag someone whose
   portal tab is hidden (chime within 60 s, title blinks, bell shakes); open the KJS Bot chat, try /help and an
   Approve on a test leave request.
2. On the server, if not done yet: `alembic upgrade head` (up to 0072) and copy `config/reminders.ini`,
   `config/bot.ini`, `config/screen.ini`, and the new `modules.ini`, `notifications.ini` and `leads.ini` lines.
3. Decide on the 12 old branches on GitHub that never had a PR (docs/code-review, feat/monitoring-extension, ...).
4. Make the Kjs-v repos private (deploy keys first).


## HR fixes by permission, and the Leave Management System (22 Dec, #185 to #196, and #199)

Merge in number order. #186 and #187 (My batches, My order boards) are a branch of their own; the rest are stacked.

Facts to fold in after the merge:
1. Half day leave works end to end (session picked, 0.5 counted). Approved half day and never came = 0.5 leave + 0.5
   absent.
2. My batches and My order boards show by permission. The team attendance report shows on screen first; the Excel needs
   `attendance.download` (new).
3. Leave has two steps: the manager (`users.reporting_to`), then HR (`leave.approve_hr`). No manager = straight to HR.
   One person who is both decides once. Admins may approve their own leave for now (Vineet, to change later).
4. Tables: `leave_types`, `leave_policies`, `leave_ledger` (rows are only ever added; the balance is their sum),
   `leave_balance_locks`, `leave_settings`, `leave_approvals`, `leave_days`. Migrations 0073 to 0078.
5. Too few days never stop a request: HR splits the rest into unpaid and advance. An advance takes the balance below 0
   and the next credits fill it.
6. Permissions: `leave.approve_hr`, `leave.manage` (types, policies, go-live, runs), `leave.adjust` (days by hand).
7. Switch: `leave` in `modules.ini`. `off` = as before; `admin` = HR's page works, staff see no balance; `on` = all.
   It needs `attendance`. Settings: `config/leave.ini`.
8. Documents and reasons may be medical: only the employee, who decides, and HR. Never in bells, bot, log or reports.
9. Job `leave_credits` gives, carries and ends days. Each credit has its own key, so running twice gives nothing twice.
10. Whoever HR gave the manager step to can't do the HR step too (the real manager and admins may).
11. One request: at most `max_request_days` (366), ending at most `max_days_ahead` (730) from today (`config/leave.ini`).
12. Days about to end pay an open advance first. Leave cancelled after its year closed meets the carry limit then.
13. Switched off: the person keeps the days earned until that day, and gets none for the time off. The same when they move
    out of a department that has the type; moving in gives nothing for the months before.
14. `clean_test_data` clears the go-live date and keeps the leave types and policies.
15. Dependabot skips version updates of httpx and fastapi (security ones still come): fastapi 0.168 hides the routes from
    the route tests, httpx 0.29 clashes with firebase-admin (#196).
16. Policy options (migration 0078): X days for every N calendar days (not days worked; counted from the first day of the leave
    year or the joining date), a limit on encashing, a mix (carry up to X, encash up to Y, the rest ends), and whether days
    that end may pay an advance for next year. A credit keeps the rule it was given under (`leave_ledger.own_year`).

To do when it goes live, in order:
1. `alembic upgrade head`; copy `config/leave.ini` and the new `modules.ini` and `attendance.ini` lines.
2. `leave = on` (22 Dec: staff see no balance before the go-live date). HR checks everyone's joining date and manager, sets a policy per type, picks a go-live date ahead.
3. On that day: Leave > Giving days, look at the preview and the last run. Something wrong: `leave = admin` hides balances from staff.

Known limits: leave asked for before go-live never touches a balance. Leave asked for in a new leave year before its
days are given counts as short. A changed entitlement counts from the next period. No probation. Encashment is a record
only. Not checked in a browser yet.

## Holidays and approved leave (22 Dec)

1. A holiday that is removed puts approved leave (or the half day) of that day back in attendance; HR still looks at the
   balance. A day someone punched is never touched.
2. Working on a holiday is a normal worked day, also with an approved half day: no half leave is counted.
