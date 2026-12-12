# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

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
- Fix (12 Dec, review): a record with only a note is no longer kept for good: it comes back take_back_days working
  days after its last save (the note goes into its notes). A batch always ends.
- Fix (12 Dec, review): undo (done -> to do) restarts the take-back clock. Later (not crucial): batch.size not
  lowered after a partial take-back; taken-back records can go back to the same person when colleagues aren't in yet;
  return_open_batch's returned_from keeps retired test users from being deleted by the clean-up scripts.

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
