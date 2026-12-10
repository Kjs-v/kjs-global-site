# Code review: whole repo (29 Oct 2026)

A full review of https://github.com/vineet110/kjs_m (now Kjs-v/kjs-global-site), every part of the code, not just the last change.

Reviewed at commit `7d117aa` (main, after PR #8). Line numbers are from that commit, except CR29 to CR32,
which were updated after PR #9 (`947b0eb`). PR #9 changed only frontend pages and fixed none of these findings.

Don't know a word in here? Search for it in `kb.md` (Ctrl + F).



---------------------------------------------------------------------------------------------------

## 1. How the review was done

1. Four passes:

   i.    The `/code-review` tool on the newest commits (PR #6 home page, catalogue seed, CI).
   ii.   Backend foundations and security: core, auth, sessions, permissions, files, Koko, schemas,
         models, migrations, config.
   iii.  Backend business rules: leads and SLA, auto-assign, attendance, order boards, tasks,
         analytics, background jobs, seeds.
   iv.   Frontend, deployment and CI: every page and component, `proxy.ts`, nginx, Docker,
         `deploy.sh` / `backup.sh` / `restore.sh`, GitHub workflows, scripts, superset.

2. Every finding was checked against the real code before it went in here. Things that could not be
   backed by a real "this goes wrong when..." story were dropped.

3. Not repeated here: everything already in `backlog.md` sections 8 to 11 (R1 to R30). Section 5 below
   lists the ones this review found still open.

4. Not done: the backend tests were not run (the test database container was paused). Nothing was
   changed in the code. This file is the to-do list.

5. Each "Fix" is a direction, not ready code. The first version of this file had code snippets; three
   review rounds kept finding bugs in them, because nobody had run them. So the snippets were
   removed. Write the real fix in a code PR, with a test that fails first (`prompt.md` section 6).


Severity:

   🔴  Must fix before go-live (data loss or the site going down).
   🟠  Should fix before go-live.
   🟢  Fix when convenient.



---------------------------------------------------------------------------------------------------

## 2. Summary

1. No security holes found. Sessions, cookies, CSRF, passwords, permissions, file access, log masking
   and the nginx setup are all solid (section 6 lists what was checked).

2. One serious problem: `restore.sh` can empty the live database and still say "restore done" (CR1).

3. Ten "should fix" points. Most are about running in production: health checks that can't catch a
   broken home page, rate limits that are easy to get around (IPv6) or that block the office itself,
   emails lost when the mail server is down, and no friendly error page on the public site.

4. About thirty smaller points: business-rule edge cases, small frontend bugs, and cleanups.


Suggested order of work (one PR each, small and testable):

   PR 1  Deploy safety:          CR1, CR2, CR3, CR11, CR34, CR35
   PR 2  Limits and email:       CR5, CR6, CR7, CR10
   PR 3  Business rules:         CR8, CR9, CR12 to CR18
   PR 4  Public site and portal: CR4, CR25 to CR30
   PR 5  Small cleanups:         everything else



---------------------------------------------------------------------------------------------------

## 3. Findings

### 🔴 Must fix


CR1. `restore.sh` can wipe the database and still print "restore done"  🔴  FIXED (PR #13, merged 3 Nov),
     tested by `deploy/test-restore.sh` (192 checks). Follow-ups: `backlog.md` CR1.
     Beyond a to f: the files path is checked first, a restore no longer deletes
     old backups, a failure prints how to undo it, and if `pg_restore` fails during the restore the
     transaction is cancelled.

   Where: `deploy/restore.sh:35-37` (database), `deploy/restore.sh:42` (files)

   i.    The restore runs `{ echo "DROP SCHEMA ..."; pg_restore ...; } | psql --single-transaction`.
         In a pipe, only the exit code of the last command (`psql`) counts.
   ii.   If `pg_restore` fails (wrong file, arguments swapped, a plain `.sql` dump), `psql` still gets
         the DROP / CREATE lines, runs them and commits. Then `alembic upgrade head` makes empty
         tables, and the script prints "restore done". Production is now empty.
   iii.  The files step does `find ... -delete && tar xzf -`: every uploaded file is deleted before
         `tar` has checked the archive. A bad `.tgz` leaves zero files.
   iv.   Only the safety backup taken in step 1 saves you, and nothing tells the operator to use it.

   Fix:

   a.  Quick first check of both backup files (`pg_restore -l`, `tar tzf`), before deleting anything.
       This catches a wrong file, but not a cut-off one: `pg_restore -l` only reads the table of
       contents at the start of the file.
   b.  The real check: read the whole backup first with `pg_restore -f /dev/null` (it goes through every
       part of the file without saving anything). Only if that works, drop the schema and restore from
       the file. Don't write the SQL to a temp file: it can fill the disk, and it leaves a plain copy
       of personal data lying around.
   c.  Files: `/srv/kjs_files` is a Docker volume's mount point, so it can't be renamed or replaced, and
       the container's non-root user can't create a folder next to it. Extract into a hidden folder
       inside the same volume, then swap the contents. Test this in Docker.
   d.  Test: run `restore.sh` with a wrong file and with a cut-off backup, and check that the data is
       still there both times.
   e.  `pipefail` alone doesn't fix this: it only changes the exit code after `psql` has committed.
   f.  `backup.sh:28` has the same weakness, so a cut-off nightly backup is kept as good. Give it the
       same full check, and send the output to `/dev/null` so it leaves no extra copy of the database.



### 🟠 Should fix


CR2. Health checks pass even when the home page is broken  ✅ FIXED (PR #43, 9 Nov)

   Where: `frontend/src/app/[locale]/(public)/(home)/loading.tsx`, `deploy/deploy.sh:31`,
          `frontend/Dockerfile:40`

   i.    `deploy.sh` marks a deploy as good only if `curl -f http://127.0.0.1:8080/` succeeds. The
         Docker HEALTHCHECK checks `/` too.
   ii.   PR #6 added `loading.tsx` to the home page. Next.js now sends "200 OK" plus the loading
         skeleton straight away, and the real page follows later in the same answer. If the page
         then crashes, the status is already 200.
   iii.  So a release that breaks the home page is recorded as "deploy ok" and the container stays
         "healthy".

   Fix: check a page with no `loading.tsx`, or add a tiny route that does the same API call the home
   page needs and answers 500 when it fails. Point `deploy.sh` and the Dockerfile at it.
   The route must be dynamic (`force-dynamic`) and call the API directly with `cache: "no-store"`.
   `serverGet` uses Next's cache, so a check through it, or through a cached page, keeps passing with
   the old answer while the API is down.
   Careful where it goes: `proxy.ts` sends every non-API path through next-intl, which rewrites
   `/healthz` to `/en/healthz`. A route at `app/healthz/` would always answer 404 and every deploy
   would "fail". Put it under `app/[locale]/`, or exclude it in the proxy matcher.


CR3. Backups need the backend to be running, so a crashing backend blocks deploys and restores  ✅ FIXED (earlier: backups use `run`, 9 Nov)

   Where: `deploy/backup.sh:32` (called by `deploy.sh` and `restore.sh`)

   i.    The files backup uses `$COMPOSE exec -T backend tar ...`. `exec` only works on a running
         container.
   ii.   A bad release makes the backend crash on start. You push the fix and run `deploy.sh`. Its
         first step is `backup.sh`, which fails, so the deploy stops. Same with `restore.sh`, exactly
         when you need it most.

   Fix: read the files volume with a throwaway container (`$COMPOSE run --rm --no-deps`), the pattern
   `restore.sh` already uses, instead of `exec` into the running backend.


CR4. The public site has no error page and no time limit on API calls  ✅ FIXED (PR #41, 9 Nov)

   Where: `frontend/src/lib/api.ts:43` (now `frontend/src/shared/lib/api.ts`) (fetch, no timeout), `api.ts:55` (throw);
          no `error.tsx` or `not-found.tsx` anywhere under `frontend/src/app`

   i.    `serverGet` throws when the API is down or answers 5xx. The products, category, product and
         private-label pages don't catch it. With no `error.tsx`, buyers see Next's bare "Application
         error" page: no header, no phone number, no WhatsApp button.
   ii.   No timeout: if the database is slow, the page waits until nginx gives up (504).
   iii.  After every deploy the page cache is empty, so the first minutes are exposed.
   iv.   `notFound()` shows Next's default 404, also without our header and footer.

   Fix:
   a.  A time limit on the API call (`AbortSignal.timeout`). A `signal` turns off Next's
       de-duplication of identical fetches, so pages that fetch the same path twice (for example
       `generateMetadata` plus the page) should use React `cache()`.
   b.  An `error.tsx` for the public pages ("Try again", phone, WhatsApp). It doesn't catch crashes in
       the layout of its own folder, so one level up is needed for those.
   c.  A `not-found.tsx` with our header and footer. It only shows when a page calls `notFound()`; a
       URL that matches no page needs a catch-all route (`[...rest]`) that calls `notFound()`, placed
       inside `(public)` so it finds that `not-found.tsx`.
   d.  These Next.js rules are easy to get wrong: check them in the Next 16 docs, then test each case
       (API down, unknown URL, layout crash) in the browser.


CR5. A stranger can still lock the admin out (backlog section 9 says this is fixed)  ✅ FIXED (PR #44, 9 Nov)

   Where: `backend/app/services/auth_service.py:53`, `backend/app/core/rate_limit.py:76`

   i.    There are two lockout counters. The per email + network one (10 tries) is fine.
   ii.   The second one, `login_email_failures` (100 failures in 15 min from any network), blocks the
         real person too, even with the right password from the office.
   iii.  An attacker sends 10 wrong passwords from each of 10 addresses (easy with IPv6, see CR6, or
         Tor). The admin then gets "Too many wrong passwords" for 15 minutes, and the attacker can
         repeat this forever.
   iv.   The test `test_a_stranger_cannot_lock_someone_else_out` only uses one attacker network, so
         it doesn't catch this.

   Fix:
   a.  Fix CR6 first (it makes this much harder).
   b.  Don't let the any-network counter block a network where this person logged in successfully
       recently (for example the last 30 days).
       i.    Keep that list in the database, not in memory: memory is empty after every deploy or
             restart, which is exactly when an attacker could lock the admin out again.
       ii.   If no table has it yet, a small table is a migration: decide first.
       iii.  A database read is `async`: remember the `await`, or the check is always "true".
   c.  Test: 10 attacker networks, then a correct login from the office network still works, also
       after an API restart.


CR6. Every IPv6 address gets its own rate limit, so all per-IP limits can be skipped  ✅ FIXED (PR #44, 9 Nov)

   Where: `backend/app/core/deps.py:67` (`client_ip`), `backend/app/core/security.py:41` (`hash_ip`)

   i.    Most home and mobile internet connections get a whole IPv6 "/64" block: billions of
         addresses. Our limits count each address separately.
   ii.   A bot rotating through its own block gets past every per-IP limit: enquiries (5 per hour),
         sign-ups, Koko and login. Unlimited spam leads mean a notification and an email to staff for
         each one. Koko spam uses up the daily AI budget, and real visitors get the fallback answer.

   Fix: a small helper that turns an address into a rate-limit key, counting a whole IPv6 /64 block
   as one visitor.
   i.    Only for the limits. Don't change `client_ip()`: its result is also hashed and saved in
         leads, audit logs and content rows, and those should keep the real address. Today each
         endpoint passes one `ip_hash` for both jobs, so the limiters need a second value.
   ii.   It must never crash on a bad address (`testclient` in tests, a strange header), or every
         login, sign-up, enquiry and Koko call gives a 500.
   iii.  An IPv4-mapped address (`::ffff:1.2.3.4`) is really IPv4: treat it as IPv4, or all IPv4
         visitors on a dual-stack server share one limit.


CR7. The office shares one IP, so the login and sign-up limits will block KJS staff  ✅ FIXED (PR #44, 9 Nov)

   Where: `backend/app/core/rate_limit.py:77-78`, `backend/app/services/auth_service.py:51`

   i.    `login_ip_limiter.check()` counts every login, including successful ones: 30 per network
         per 15 minutes. `signup_limiter` allows 5 sign-ups per network per hour.
   ii.   Everyone in the KJS office reaches us from one public IP.
   iii.  The real risk is go-live day: everyone signs up at once, and the 6th person from the office
         in an hour gets "Too many requests".
   iv.   Logins are a smaller risk: sessions last `SESSION_DAYS` (7), so staff don't all log in each
         morning, and the 15 minutes is a sliding window, not a fixed wait.

   Fix:
   a.  Count only failed logins for the per-IP limit (`blocked()` at the start, `hit()` on failure,
       same as `login_failures`).
   b.  Move both numbers to `config/app.ini` (for example 100 and 30).
   c.  Optional: an allow-list for the office IP, if KJS IT gives it to us.


CR8. Turning a feature off only hides it; the API still works  ✅ FIXED (PR #45, 9 Nov)

   Where: `config/features.ini` is only read for the frontend (`core/config/ini.py`);
          `api/v1/endpoints/koko.py` and `public.py` never check it

   i.    `koko = false` hides the chat button, but `POST /api/v1/koko/chat` still calls the AI.
         `configurator = false` still accepts leads with `source="configurator"`.
   ii.   A bot is spamming Koko and the admin turns Koko off to stop the cost. The bot calls the API
         directly and keeps spending AI calls up to the daily limit, every day.

   Fix: `koko_chat` refuses when the `koko` flag is off, and `lead_service.create` refuses sources
   whose feature is off. Add a test per flag.


CR9. A disabled employee's open batch of buyers is stuck forever, and admins can't see it  ✅ FIXED (PR #45 (disabled accounts; leave case: backlog R50), 9 Nov)

   Where: `backend/app/services/auth_service.py:134` (`set_status`), `assign_service.py`
          (`has_open`, `update_record`, `overview`)

   i.    Buyers in an open batch have status `assigned`, and only the batch owner can change them.
   ii.   Disabling a user doesn't touch their batch, no admin screen can take it back, and the
         overview lists only active users, so it is hidden too.
   iii.  An employee leaves with 20 buyers half done. Those buyers are never given to anyone again
         and don't show as "unassigned" either.
   iv.   Same during a long leave. A leave is "not available" (`set_availability`), not a disabled
         account (`set_status`), so a fix only in `set_status` doesn't cover it.

   Fix:
   a.  When a user is disabled, put their unfinished buyers back to "new" and mark the batch with a
       new status such as "returned". Not "done": that means "finished", and the history and reports
       would count a half-done batch as completed.
   b.  For leave: an admin "take back batch" button (`assign.manage`) is simpler and safer than doing
       it automatically every time someone switches availability off. Decide which first.
   c.  Test both cases.


CR10. When the mail server is down, emails are lost for good, about one every 3 minutes  ✅ FIXED (PR #45, 9 Nov)

   Where: `backend/app/services/notification_service.py:131-145`

   i.    When `_smtp_connect()` fails, the error is re-raised inside the per-email `try`, so the first
         email of the batch gets `email_attempts += 1`.
   ii.   The job runs every minute. The same oldest email takes the failure each time; after 3 runs it
         is marked `failed` and never retried. Then the next email starts losing attempts.
   iii.  A one-hour mail outage loses about 20 emails, including new-lead and SLA alerts.

   Fix: a failed connection is not this email's fault. When the connect fails, put every claimed row
   back to `pending` without touching `email_attempts`, and stop this run. Count attempts only when
   `send_message` itself fails. Test: connection fails 5 runs in a row, then works, and every email is sent.


CR11. The running API has the database superuser password  ✅ FIXED (PR #43, with R7, 9 Nov)  (adds to R7)

   Where: `deploy/docker-compose.prod.yml:39` (`env_file: .env`),
          `deploy/.env.production.example:16` (`POSTGRES_PASSWORD`), `:19` (`MIGRATION_DATABASE_URL`)

   i.    `env_file: .env` passes the whole file to the API container. That includes both
         `POSTGRES_PASSWORD` and `MIGRATION_DATABASE_URL`, and each one gives the password of `kjs`, the
         Postgres superuser. This undoes the "least privilege" `kjs_app` user from `grants.sql`.
   ii.   If the app were ever broken into, the attacker would get superuser, and with it shell
         commands on the database container (`COPY ... TO PROGRAM`).

   Fix: split `.env` by who needs what (this is R7, so do them together). The running API needs
   neither secret; only the migration step needs `MIGRATION_DATABASE_URL`.
   a.  Three files, all git-ignored already:
       i.    `deploy/.env.backend`: everything the app reads (`DATABASE_URL` with `kjs_app`, mail, and so
             on), and no superuser secret. The backend uses `env_file: .env.backend`.
       ii.   `deploy/.env.migrate`: `MIGRATION_DATABASE_URL`, readable only by the deploy user
             (`chmod 600`). Passed to the migration step only.
       iii.  `deploy/.env`: stays for compose's own `${...}` values (`POSTGRES_PASSWORD`, `TAG`).
   b.  **Both** `deploy.sh` and `restore.sh` run migrations, so both need `.env.migrate`.
   c.  Both scripts use `set -euo pipefail` and don't load `.env` into the shell. (`deploy.sh:33` does
       rewrite its `TAG=` line, so `TAG` must stay in `deploy/.env`.) Loading the value must
       not stop the script silently (for example when the file is missing): it must print a clear
       message, and in `restore.sh` it must happen before the app is stopped.
   d.  `alembic/env.py` silently falls back to `DATABASE_URL` when the value is empty (see CR24 vi).
       Refuse that only in production (`APP_ENV=production`): `.env.example` leaves it empty and local
       development relies on the fallback.
   e.  Rollout order matters. Once compose says `env_file: .env.backend`, a server without that file
       will most likely fail every compose command, including the 02:30 backup and `deploy.sh`. Create
       both new files on the server **before** pulling this change. Add example files and README steps.
   f.  Test a deploy, a restore and a backup after it.



### 🟢 Fix when convenient: backend


CR12. Re-opening a lead that was closed on time sends a false "not closed in time" alert  🟢

   27 Nov: fix in PR #124. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/services/lead_service.py:192` (reopen), `:260` (`sla_check`)

   i.    R4 covers a lead at level 2. This is the other case: a lead closed on time has level 0 or 1.
         Re-opening it clears `resolved_at`, and the resolve timer still counts from `created_at`.
   ii.   A lead was closed in 30 minutes. A week later the buyer replies and staff click Reopen.
         Within a minute everyone gets "Lead not closed in time", and the breach count goes up.

   Fix: save a `reopened_at` and count the resolve timer from it (same root as R3 / R4). Add a test.
   Not the shortcut of setting `escalation_level = 2` on reopen: `sla_check` skips level 2, so a
   reopened lead would never be alerted on again, even if it sits untouched for weeks.


CR13. "Step done" and "finish board" at the same moment leave open tasks on a finished board  🟢

   27 Nov: already fixed (checked 27 Nov: the step action locks the board). Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/services/board_service.py:255` (`_step_for_action`), `:301` (`finish`)

   i.    The two actions take different locks. `complete_step` reads "board is active" before
         `finish` commits, then starts the next step and creates its tasks after `finish` already
         closed the board's tasks.
   ii.   Result: tasks of a cancelled board stay "todo" and show overdue forever (what A70 was meant
         to stop).

   Fix: give `_visible_board` a `lock` option and use it in `_step_for_action`, so the board row is
   locked first. Both actions then wait for each other.
   Not plain `_board(db, code, lock=True)`: it has no member check, so a non-member would get a 403 for
   a real board and a 404 for a fake one, and could find out which board codes exist. Non-members must
   still get a 404 before any step check. Add a test.


CR14. A night-shift missed punch can't be fixed  🟢

   Where: `backend/app/services/attendance_service.py:168-171`

   i.    Both times are placed on the same `day`, and "check-out before check-in" is refused.
   ii.   Someone works 22:00 to 06:00 (allowed, A68) and forgets to check out. Asking for 22:00 / 06:00
         is refused.

   Fix: let the employee say so, with a "check-out was the next day" tick box, instead of guessing
   from the times. Then refuse check-out before check-in, shifts longer than `MAX_SHIFT`, and times
   in the future.
   i.    Why not "if check-out is before check-in, add a day": someone who types 18:00 / 09:00 by
         mistake (meaning 09:00 to 18:00) would get a 15-hour night shift, which `MAX_SHIFT` (16 h)
         lets through, instead of an error.
   ii.   The future check must compare the full date and time with now, for every request, not only
         with the tick box. Only `day` is checked today, so at 10:00 someone can already ask for
         09:00 to 18:00 today, and at 23:00 "22:00 to 06:00 next day" would be a check-out that hasn't
         happened yet.
   iii.  Needs a small frontend change (the tick box) as well. The tick box is a guess at how HR
         wants this: confirm it first (`backlog.md` section 3).


CR15. Background jobs can alert about something that was just fixed  🟢

   27 Nov: fix in PR #127. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `lead_service.py` (`sla_check`), `board_service.py` (`board_alerts`)

   i.    The job reads lead 42 as "new". At that moment the employee logs a call and saves. The job
         then emails everyone "Lead not answered in time" about a lead that was just answered. Same
         for a board step marked done at that moment.

   Fix: find the late rows first without locking, then lock each one (`SKIP LOCKED`) and check it
   again before alerting. A row being edited is skipped and checked fresh next minute.
   Not a lock on the whole job query: `sla_check` reads every open lead, so it would lock all of
   them every minute and staff saving a lead would have to wait.


CR16. Board tasks let one employee edit colleagues' tasks  🟢

   27 Nov: fix in PR #123. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/services/board_service.py:193` (`created_by=actor.id`),
          `backend/app/services/task_service.py:70` (the creator may edit)

   i.    When A marks step 1 done, every step-2 task for B and C is saved as "created by A".
   ii.   A can now change B's and C's tasks (mark done, change due date) without `tasks.assign`.

   Fix: `created_by=None` for tasks the board makes (the column allows it, and the task list handles it).
   Not `board.created_by`: the board's creator could then edit everyone's tasks, which is the same leak.


CR17. Buyer import: two gaps in the duplicate check  🟢

   27 Nov: fix in PR #123. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/services/assign_service.py` (`import_records`)

   i.    Rows without an email are matched by company name only. "Metro Cash & Carry" in five
         cities with phone numbers only: one is imported, four are skipped as "already imported".
         Fix: when the email is empty, match by company + phone.
   ii.   Two uploads of the same file at the same moment both import everything (the "clicked twice"
         case A72 meant to stop). Fix: `SELECT pg_advisory_xact_lock(...)` at the start of the import.


CR18. "My leads" has no paging and can hide old open leads  🟢

   27 Nov: already fixed (checked 27 Nov: My leads pages with offset). Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/api/v1/endpoints/employee.py:38`

   i.    It returns the newest 200, closed ones included. An old lead still in "contacted" (a long
         negotiation) falls off the list.

   Fix: add `offset` like the admin list, or by default show all open leads plus the last N closed.


CR19. A product with a long name: uploading its file gives a 500 and leaves a stray file  🟢

   27 Nov: fix in PR #124. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/models/file.py:22` (`owner_id` is `String(60)`),
          `backend/app/services/catalog_service.py:15` (slugs up to 110 characters)

   i.    "Premium Instant Coffee Stick Pack Private Label Export Grade 2g" has a slug over 60
         characters. Uploading its photo: the file is saved to storage, then the database insert
         fails ("value too long"), the admin sees a 500, and the file stays in storage with no row.

   Fix: a migration widening `files.owner_id` to `String(120)` (and the model). In `upload()`, if the
   database insert fails after `put`, delete the stored file.


CR20. Holiday name has no length limit (500 instead of a clear error)  🟢

   27 Nov: fix in PR #121. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/api/v1/endpoints/admin.py:192-194`

   i.    `HolidayIn.name: str` has no limit, but the column is `String(120)`; an empty name is also
         accepted.

   Fix: make it `OneLine` with a minimum length and `max_length=120`. Worth one pass over every input
   model to check that its `max_length` matches its column size.


CR21. Product names with no English letters get an empty web address  🟢

   27 Nov: fix in PR #123. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/services/catalog_service.py:14` (`slugify`)

   i.    `slugify("चॉकलेट बार")` returns `""`. The product's page address becomes `/products/`
         (unreachable), and the next such product gets "already exists".

   Fix: refuse a name whose slug comes out empty, with a clear message ("needs at least one English
   letter or number").


CR22. With R2 storage, public spec sheets always download instead of opening  🟢

   27 Nov: fix in PR #125. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/services/file_service.py:155`, `backend/app/core/storage.py` (`url`)

   i.    `download()` always asks R2 for `response-content-disposition: attachment`, even for public
         website files that should open in the browser.

   Fix: pass an `inline` flag through `download()` to `url()` and use it for public files.


CR23. Seeding the catalogue can add products into a hidden category  🟢

   27 Nov: fix in PR #123. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `backend/app/seed_catalogue.py:257` and below

   i.    The seed reuses any category with the same slug, including one an admin has turned off.
         New products go into it as active, but the site hides products of inactive categories, so
         they never show, and the script still prints "added".

   Fix: skip (or warn about) categories that are inactive, or turn them back on explicitly.


CR24. Smaller backend points  🟢

   27 Nov: i, iv in PR #123; ii in PR #125; v in PR #132; iii still open (A79 decision). Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   i.    `analytics_service.py:58-60`: "tasks done" is grouped by name, so two staff with the same
         name are merged. Group by `User.id, User.name`.
   ii.   `board_service.py` (`add` + `_start_step`): step-1 members get two notifications and two
         emails for one event. Skip `board.added` for them.
   iii.  `attendance_service.py`: the approver can't see the person's real punches for the day being
         corrected. Show the current check-in / check-out next to the request. A "within 30 days"
         limit needs a decision: see `backlog.md` A79.
   iv.   `jobs/runner.py:4-7`: the comment says the lock makes each job run once per tick, but the
         lock ends at the first `commit()`. `send_emails` commits often (safe anyway thanks to
         `SKIP LOCKED`). Fix the comment so nobody relies on it.
   v.    `backend/requirements.txt`: `pytest`, `pytest-asyncio`, `freezegun` are installed in the
         production image. Move them to `requirements-dev.txt`.
   vi.   `backend/alembic/env.py`: if `MIGRATION_DATABASE_URL` is empty it falls back to the pooled
         URL without turning off the statement cache, so migrations through the Neon pooler can
         fail. Require the direct URL, or use the same `connect_args` as the app.
         ✅ vi fixed in 7d7350c (9 Nov): `env.py` refuses to run in production without `MIGRATION_DATABASE_URL`.
   vii.  `auth.py:61`: `ProfileIn.phone` is a plain `str`; sign-up uses `OneLine`. Use `OneLine` so a
         line break can't get into a phone number that ends up in emails.
         ✅ Fixed in PR #16 (3 Nov): every phone input uses the `Phone` type (`schemas/common.py`).



### 🟢 Fix when convenient: frontend


CR25. Task due times use the laptop's time zone, but the page says "IST"  🟢

   27 Nov: already fixed (checked 27 Nov: the tasks page reads the box as IST). Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `frontend/src/app/[locale]/(employee)/employee/tasks/page.tsx:40`

   i.    `new Date(f.due)` reads the time in the laptop's zone. A salesperson in Dubai sets "17:00"
         and it is saved as 18:30 IST.

   Fix: read the time as IST, the way the website admin page already does. Better, move that helper
   into `portal/ui.tsx` and use it in both pages.


CR26. Koko widget: double leads, small screens, screen readers  🟢

   27 Nov: fix in PR #128. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `frontend/src/components/public/KokoChatWidget.tsx:56`, `:80`

   i.    `sendLead` has no "busy" guard: a double-click sends two leads and two staff alerts. Add a
         `sending` state and disable the button.
   ii.   The panel is a fixed 520 px tall. On a phone held sideways (~375 px) the close button is off
         screen. Cap its height to the screen (`dvh` units).
   iii.  Replies aren't announced to screen readers and the input has only a placeholder. Add
         `aria-live="polite"` on the message list and an `aria-label` on the input.


CR27. Portal stays on "Loading..." forever if the session check fails with anything but 401  🟢

   27 Nov: already fixed (checked 27 Nov: PortalShell has an error state with Try again). Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `frontend/src/components/portal/PortalShell.tsx:64-67`

   i.    A 500, a 502 during a deploy, or no network leaves the page on "Loading..." with no message.
   ii.   The check also runs again on every page change (`pathname` in the effect's list), which
         costs the slow `/auth/me` call (R30) each time.

   Fix: show "Can't reach the server. Retry" on other errors, but only while `me` isn't loaded yet.
   Keep the check on every page change. `PortalShell` is in the layout, so it stays loaded across
   portal pages, and this check is what sends an expired or disabled user to login. It already runs
   in the background once `me` is set. To make it cheaper, fix R30.


CR28. After login, a portal link loses its query string  🟢

   27 Nov: fix in PR #120. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `frontend/src/proxy.ts:24` (no cookie), `frontend/src/components/portal/PortalShell.tsx:65`
          (cookie there, session expired)

   i.    `/admin/leads?status=new` becomes `/admin/leads` after the login redirect.
   ii.   Both places lose it. A returning user with an expired session goes through `PortalShell`, not
         the proxy, so fixing only the proxy would miss what may be the common case.

   Fix: put the path plus the query string in `next` in both places (`safeNext` already checks it). In
   the proxy, the copied URL still carries the original query, so clear it first, or `?status=new` also
   ends up on the login page. Test both paths.


CR29. Home page: empty banner text when one API call fails  🟢

   27 Nov: fix in PR #120. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `frontend/src/app/[locale]/(public)/(home)/page.tsx:57`

   i.    `texts()` returns `{}` when `/public/texts` fails, and the fallback is now `''`. The comment
         "the backend always sends one" misses this case. The banner shows a headline with no text.

   Fix: put back a real fallback sentence (as the old page had).


CR30. Home page: "50+ product families" when there are none  🟢

   27 Nov: already fixed (checked 27 Nov: the '50+' stat is gone). Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `frontend/src/app/[locale]/(public)/(home)/page.tsx:133`

   i.    `products.length || '50+'`: with an empty catalogue (fresh setup, a 404, or during a build) the
         panel says "50+" while the section below says the list is "being published". When the API
         fails, `serverGet` throws and the page crashes instead: that's CR4.

   Fix: hide that stat when the list is empty.


CR31. Home page: the only `h1` is hidden  ✅ FIXED (f537ad6, 3 Dec)

   Where: `frontend/src/app/[locale]/(public)/(home)/page.tsx:96`

   i.    The `h1` is `sr-only` (invisible) and the visible headline is an `h2` inside a carousel
         slide. Search engines may give hidden headings less weight.

   Fix: make the first slide's headline the visible `h1`.


CR32. `Reveal.tsx` measures every waiting block on every scroll  🟢

   27 Nov: fixed in `fix/coderabbit-leftovers`: the scroll check runs at most once per animation frame. (The 27 Nov
   "already fixed" was wrong: the shared IntersectionObserver didn't change the per-scroll measuring; CodeRabbit on #131.)

   Where: `frontend/src/components/public/Reveal.tsx:88` (now `frontend/src/shared/ui/Reveal.tsx`) (`onScrollOnce`)

   i.    Each scroll event calls `getBoundingClientRect` on each of the ~25 blocks still hidden, on
         top of the IntersectionObserver that already watches them. This can make scrolling jerky on
         cheap phones.

   Fix: keep the scroll check, but run it at most once per frame (`requestAnimationFrame`) or once
   when scrolling stops (`scrollend`).
   Don't remove it and rely on the IntersectionObserver alone. The check exists for blocks that a
   fast scroll or a jump ("Explore the range") skips over: they end up above the screen without
   ever "intersecting", so they would stay invisible (the old bug the check fixed).


CR33. `npx tsc --noEmit` fails on a fresh clone  ✅ FIXED (CI and `frontend/CLAUDE.md` item 1 run `npx next typegen` before `tsc`)

   Where: `frontend/next-env.d.ts` (removed from git), `docs/kb.md` (TypeScript entry)

   i.    CI runs `next typegen` first, but `kb.md` tells you to run `npx tsc --noEmit`. On a fresh
         clone that shows type errors that aren't real.

   Fix: `kb.md` now says to run `npx next typegen` first (done in the PR that added this file).
   Optional: a `"typecheck"` script in `package.json` that does both.



### 🟢 Fix when convenient: deployment and CI


CR34. Postgres says "ready" too early on the very first start  🟢

   27 Nov: fix in PR #126. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `deploy/docker-compose.prod.yml:27`

   i.    `pg_isready` without `-h` checks the local socket. On first start, Postgres runs its setup
         scripts on a temporary server that only listens there, then restarts. The first `deploy.sh`
         can run migrations during that restart and fail. Running it again works.

   Fix: give `pg_isready` the network address (`-h 127.0.0.1`), plus the user and database.


CR35. `deploy.sh` runs its old self after `git pull`  🟢

   27 Nov: fix in PR #126. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `deploy/deploy.sh:12`

   i.    bash keeps reading the file it already opened. A PR that adds a deploy step only takes
         effect on the second deploy after the merge.

   Fix: after `git pull`, start the new script once (`exec`), with a flag so it doesn't pull again.
   Careful: the script has already done `cd "$(dirname "$0")"`, so a relative `$0` like
   `deploy/deploy.sh` no longer points at the script. Test it from the repo root and from cron.


CR36. CI tests on Postgres 16, production runs Postgres 17  🟢

   27 Nov: fix in PR #126. Merged into main 27 Nov (#116/#119 via #139, #118 via #140); anything this line calls open or a Vineet step still is.

   Where: `.github/workflows/ci.yml:19` (`pgvector/pgvector:pg16`), `deploy/docker-compose.prod.yml:16`

   Fix: use `pgvector/pgvector:pg17` in CI and in the root `docker-compose.yml` (both `db` and
   `test-db`), so the Postgres version matches production.
   Careful: a Postgres 16 data folder can't start on 17. Anyone with data in the local `pgdata` volume
   must dump and reload it, or recreate the volume, or `docker compose up -d db` will fail.
   Not plain `postgres:17-alpine`: no migration uses pgvector, but `backend/alembic/init_roles.sql` line 2
   creates the `vector` extension, so the local test database wouldn't start. To move to the plain image
   later, that line has to go first.


CR37. The AI review workflow fails on PRs from forks and loads an unpinned plugin  ✅ FIXED (e626831, 9 Dec: both review-bot workflows removed)

   Where: `.github/workflows/claude-code-review.yml:4`, `:26`, `:39`, `.github/workflows/claude.yml:25`

   i.    It runs on every `pull_request`. Fork and Dependabot PRs get no secrets, so it fails with a red ✗.
         Fix: run it only for PRs from this repo (an `if:` on the job).
   ii.   `plugin_marketplaces` points at another repo's main branch, so it runs whatever is there that
         day. Pin it to a commit (same idea as R8).
         Worth watching together with this: the token is not fully read-only. It can read the repo, and
         both workflows also have `id-token: write` (the action uses it to log in), so the unpinned
         plugin runs in a job that can request login tokens.
   iii.  Checked and fine: no `pull_request_target`, no untrusted text in `run:` steps, only people with
         write access can trigger the bot.


CR38. `superset/` is unused and unsafe if anyone starts it  🟢

   Where: `superset/`, `.env.example` (`SUPERSET_ADMIN_PASSWORD=admin`)

   i.    No compose file uses it. No `SECRET_KEY`, default password `admin`, open CORS.

   Fix: delete it, or add a README line "not used, see backlog".


CR39. Process: new ideas were not added to `kb.md`  ✅ FIXED (`kb.md` now has createPortal, IntersectionObserver, `next typegen`, `inert`, `:has()` and the rest)

   i.    PR #6 brought in createPortal, IntersectionObserver, `next typegen`, the `inert`
         attribute, CSS `:has()`, `loading.tsx` streaming and capture-phase listeners. `prompt.md`
         says every new idea goes into `kb.md`; most are missing.

   Fix: add 2 or 3 lines for each. Done in the PR that added this file.



---------------------------------------------------------------------------------------------------

## 4. Tests that are missing

1. Backend

   i.    `restore.sh` with a wrong file (CR1).
   ii.   Login lockout with 10 attacker networks, then a correct login from the office (CR5).
   iii.  Mail server down for several runs, then back: no email lost (CR10).
   iv.   Each feature flag off: its API refuses (CR8).
   v.    Disabling a user with an open batch (CR9).
   vi.   Reopen a closed lead, then run `sla_check` (CR12).
   vii.  Finish a board while a step is being marked done (CR13).
   viii. Night-shift regularization (CR14).
   ix.   `sla_check` racing a status change (CR15).
   x.    "Run now" and the auto-assign job at the same time.
   xi.   Two imports of the same file at once (CR17).
   xii.  `add_note(kind="call")` on an unassigned lead takes ownership.
   xiii. Employee lead list beyond 200 (CR18).

2. Frontend (tests use Node's built-in runner: `npm test` in `frontend/`, files in `frontend/tests/`)

   i.    `safeNext` and `safeLink`: `//x`, `/\x`, `/\t/x` are refused.
         ✅ `safeNext` covered in `tests/lib.test.mjs` (`safeLink` has no test yet).
   ii.   `catalogue.ts` parsers, including Windows line breaks (R22).
   iii.  Public pages still render something useful when the API is down (CR4).

3. Scripts: run `shellcheck` on `deploy/*.sh` in CI.



---------------------------------------------------------------------------------------------------

## 5. Already in the backlog and still open

This review hit these again. They are already written up in `backlog.md` (R7 in section 8, the
others in section 10); no new entry.

1. R17: carousel pauses only on mouse hover. Also: a keyboard user loses focus when the slide
   changes, and it keeps moving for "reduce motion" users.
2. R18: quick view copies the modal; it is also not a portal, so it would break inside a moved
   element the way EnquiryButton did.
3. R19 + R22: product items read from description text with a strict pattern.
4. R21 + R26: progress bar runs for 10 s on download links / failed navigation. Better long-term fix:
   use Next 16's router hook (`onRouterTransitionStart` in `instrumentation-client.ts`) instead of
   guessing from clicks; that removes the 10 s timer and `data-no-progress`.
5. R24: carousel picture keys use the image path.
6. R7: extended by CR11 above.



---------------------------------------------------------------------------------------------------

## 6. Checked and looks fine

1. Sessions: random 32-byte token, only its hash stored, UTC expiry. Cookie is HttpOnly, SameSite=Lax,
   Secure in production. Disabling a user or changing a password ends their other sessions.

2. CSRF: every request that changes data needs the `x-requested-with` header, and CORS only allows it
   from our own sites. Unsafe origins are refused at start in production.

3. Passwords: scrypt, constant-time compare, run off the main thread, dummy hash so "no such user"
   takes as long as "wrong password". No reset flow, so no reset-token risks.

4. Permissions: every route has the right permission check. A non-admin approver can't touch admins,
   re-enable accounts, or give permissions they don't have.

5. Files: type and size checked, storage names built only from a safe name, the local driver refuses
   paths outside its folder, downloads sent with `nosniff` and a sandbox, public site sees only public
   files of live products, board files only for members.

6. Client IP: Cloudflare / forwarded headers trusted only from our own proxy, matching nginx.

7. Logs: emails and phones masked, secrets hidden, query values hidden, request ids checked.

8. Errors: only real duplicates give 409; one error shape with the request id.

9. Config: a bad `.ini` change is refused and the last good config stays; production refuses weak
   secrets, localhost origins and non-https addresses.

10. Business rules: SLA working-minutes maths (nights, Sundays, holidays, IST to UTC), escalation sends
    each alert once, lead locking, status rules (A69), auto-assign lock and fairness, one open batch,
    attendance locks and A67, board step plan and lock, task due "today" at IST midnight, email job
    claim and retry, seeds safe to run again.

11. Migrations match the models (read, not run), except CR19.

12. Frontend: no open redirect after login (`safeNext`), no XSS (the only `dangerouslySetInnerHTML` is
    escaped JSON-LD, Koko and admin text shown as plain text, links through `safeLink`), server fetches
    send no cookies so the page cache can't leak one person's data, no hydration problems found.

13. nginx: security headers on every location, big uploads only on the two upload addresses, real-IP
    handling matches the backend, CSP fits our assets.

14. Docker and scripts: containers run as non-root users, no secrets baked into images, Postgres only on
    127.0.0.1, backups written to a temp file and checked before old ones are deleted (a quick check
    only, see CR1 f), `deploy.sh` records the new version only after the health check (but see CR2).

15. CI: `ci.yml` is read-only and has no untrusted input in its steps.
