# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## 28 Nov: clear the test employees so they can sign up fresh (branch fix/reset-test-staff)

1. Why: every employee so far is a test account. Signing up again with the same email said "already exists", because our users table still had the old row.
2. Retire, not delete: about 30 tables point at a person, the activity log too (it can't be edited), so a real delete isn't possible. `app/reset_staff.py` instead, for every employee (never an admin):
   1. deletes the Firebase login (first; if Google fails, the person is left as is and listed),
   2. changes the email to `removed-<id>@invalid`, so the real email is free,
   3. disables the row, unlinks it from Firebase and logs them out,
   4. sends their open leads back to unassigned and returns their open batch.
3. Run on the server (Mon 30, after the re-test and a backup), from `deploy/`:
   1. `docker compose -f docker-compose.prod.yml exec backend python -m app.reset_staff` (check only: lists who)
   2. Same with `--apply` (does it). `--keep a@x.com,b@y.com` protects named employees.
4. Then `require_verified_email = true` (a separate one-line PR, after the re-test: unverified test accounts would be blocked).
5. Tests: `tests/test_reset_staff.py` (check mode changes nothing, admins untouched, same email signs up fresh, Firebase down = nobody half-done).
6. Review fixes (28 Nov): a `--keep` email that matches no employee stops it before anything changes; a database error skips that person (rolled back) and the rest carry on; exit code 1 when anyone failed. Skipped, by decision: re-check after the lock (2), lead notes credited to the first admin (5), open tasks and `reporting_to` left on the retired row (6, already a backlog gap).

## 28 Nov: require a verified email again (branch fix/require-verified-email)

1. `config/app.ini` `require_verified_email = true`. Merge only on Mon 30, after the re-test and `python -m app.reset_staff --apply` (#149): earlier, the re-test's unverified test accounts are blocked.
2. Changes an earlier decision (memory.md item 55: email checks off; backlog R126.iv: on only after SMTP). Vineet, 28 Nov: on now, before SMTP. Few employees, so mails in spam are manageable; staff are told to check spam.
3. To fold later: memory.md item 55 and backlog R126.iv say it is on again.
