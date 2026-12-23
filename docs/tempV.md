# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Still open after the folds of 15, 22 and 23 Dec

Not folded: these are steps to do, not facts yet.

1. Check by eye on the dev site (the backend tests of #132-#138 ran only in CI): two browsers, tag someone whose
   portal tab is hidden (chime within 60 s, title blinks, bell shakes); open the KJS Bot chat, try /help and an
   Approve on a test leave request.
2. On the server, if not done yet: `alembic upgrade head` (up to 0078) and copy `config/reminders.ini`,
   `config/bot.ini`, `config/screen.ini`, `config/leave.ini`, and the new `modules.ini`, `notifications.ini`,
   `leads.ini` and `attendance.ini` lines. Leave go-live steps: backlog R188.
3. Decide on the 12 old branches on GitHub that never had a PR (docs/code-review, feat/monitoring-extension, ...).
4. Make the Kjs-v repos private (deploy keys first).

## Sentry for backend crashes (23 Dec 2026, branch feat/sentry-backend)

1. New package `sentry-sdk` 3.1.0 (approved by Vineet), EU data region. All code in `backend/app/core/sentry.py`; how to
   remove it is at the top of that file. Raises R45 / R81.
2. Every error-level log line becomes one Sentry issue, with our request_id as a tag. No request data, user, SQL,
   variables, tracing or profiling is sent; emails and phones are masked; the text of database errors is left out.
3. Off when `SENTRY_DSN_API` is empty. To switch on: put the DSN in `deploy/.env` on the server, then deploy.
4. Next PR: the frontend (`@sentry/nextjs`): crashes in a visitor's browser.
