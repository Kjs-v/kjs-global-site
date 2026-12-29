# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Still open after the folds of 15, 22, 23 and 24 Dec

Not folded: these are steps to do, not facts yet.

1. Check by eye on the dev site (the backend tests of #132-#138 ran only in CI): two browsers, tag someone whose
   portal tab is hidden (chime within 60 s, title blinks, bell shakes); open the KJS Bot chat, try /help and an
   Approve on a test leave request.
2. On the server, if not done yet: `./deploy.sh` (it pulls the config and runs the migrations, up to 0083). First the two
   `STAFF_BOT_...` lines in `deploy/.env` (backlog R193). Leave go-live steps: backlog R188.
3. Decide on the 12 old branches on GitHub that never had a PR (docs/code-review, feat/monitoring-extension, ...).
4. Make the Kjs-v repos private (deploy keys first).

## Admin locks a laptop by hand (28 Dec 2026, branch feat/monitoring-admin-lock)

1. What: Lock and Unlock buttons on Employee Monitoring > Laptops, admins only, with an optional message for the lock
   screen (300 characters). Unlock also opens an automatic lock; a waiting request then counts as approved.

2. Rules: works off duty, on breaks and in meetings. Checking out never opens it. Only an admin linked to an owner / HR /
   IT monitoring account can lock or unlock; a manager can't approve this kind of lock. Never your own laptop.

3. Needs the monitoring server from its branch feat/admin-lock FIRST (new routes, migration a9c4e7d2f1b6, which runs by
   itself when the server starts). No migration here.

4. No new agent: 0.3.0 shows the admin's message, 0.2.0 locks too but shows its usual text.

5. A request about such a lock goes to the admins only (list and bell), not to the manager. The
   office TV then says "A laptop is locked", without the name. Unlock shows a waiting request first and approves it.

6. Activity log: monitoring.laptop_locked (with the message) and monitoring.laptop_unlocked, each also with "_sent".

7. Still to do: try it on one real laptop.

## Restore a removed laptop (28 Dec 2026, branch feat/restore-laptop)

1. What: a Restore button on removed laptops (Employee Monitoring > Laptops > Show removed), admins only.

2. The laptop connects again with the key it has: nothing to install, old records stay, no lock.

3. Refused: the person's account is not active, or the laptop was added again since (use the newer entry).

4. Needs the monitoring server from its branch feat/restore-laptop FIRST (new route). No migration in either.

5. Why: 28 Dec, a laptop with agent 0.1.2 stayed on its lock screen after it was locked and removed.

6. Activity log: monitoring.laptop_restored, also with "_sent".
