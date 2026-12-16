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

