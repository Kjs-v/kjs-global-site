# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Error alerts by email (23 Dec 2026, branch feat/error-emails)

1. The backend logs an error -> everyone holding `jobs.manage` gets one email and a bell, within a few minutes. Sentry
   was tried and dropped the same day: our own logs and email do it, with no new package or service.
2. `core/error_watch.py` counts error-level log lines in memory (same event, type and place = one group); the job
   `error_alerts` (`services/error_alert_service.py`) sends them through the normal notifications. No migration.
3. The same error is told again after `notifications.ini` `error_repeat_minutes` (60), also in Settings > Background
   jobs, where the alerts can be switched off. The error's own text is never sent (it can hold personal data).
4. Not covered: the server, database or mail server down (needs the outside uptime check, R82), and crashes in a
   visitor's browser. Raises R45 / R81.

## Error alerts: two gaps closed (23 Dec 2026, branch fix/error-alert-gaps)

1. An alert names every error. It named the 10 most frequent and marked the rest as told, so a rare one could be lost.
2. A broken config file at startup is now alerted: the counter listens before the first config load
   (`setup_logging(watch)` in `main.py`).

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

## Portal menu: pinned or auto-hide, and Reset order with Undo (23 Dec 2026, branch feat/menu-pin)

1. Computer: a pin in the menu (and ☰) keeps it open, remembered in this browser (`localStorage` `kjs_menu_pinned`;
   the old per-tab `kjs_menu_open` is gone: `kb.md` still names it). Not pinned (the start for everyone): hidden, and it
   slides out over the page when the mouse reaches the left edge or moves there fast; it hides when the mouse leaves.
2. Not while a mouse button is held or a dialog is open, and a fast move to the top bar (the ☰ button) doesn't count.
   Phones and touch: as before, ☰ only. Unpinning with a finger closes the menu at once (it stayed until the next tap).
3. Rules in `shells/portal/menu-peek.ts` (tested), opening and closing in `useMenu.ts` (moved out of PortalShell.tsx).
4. Reset order is a real button; after it, Undo shows for 8 seconds and brings back the exact order.

## KJS Bot does the work, PR 1: the bot button (23 Dec 2026, branch feat/bot-button)

1. A round 🤖 button at the bottom right of every portal page opens the person's own KJS Bot chat in a small window:
   the same chat as on the Chat page (`features/chat/BotButton.tsx`, `BotPanel.tsx`). No AI yet: commands only.
2. `POST /api/v1/chat/bot` gives my bot chat and makes it the first time. Before, it was made only when the first
   notification was copied. Refused (404 `module_off`) while chat or the bot is switched off.
3. Not on the Chat page (KJS Bot is in its list; Send is in that corner). Above the bottom bar on Attendance and Ticket
   settings (`botSpot.ts`). Under dialogs and pop-ups, so it never covers their buttons.
4. The list helpers of the chat page moved to `messageList.ts`, used by both. The phone window closes when a link in it
   is followed.
5. `STAFF_BOT_KEY` is in both example env files; nothing reads it until PR 2.
6. The window's code failing to download (offline, a deploy) shows an error with Try again inside the window. With
   `next/dynamic` it replaced the whole portal, and a half-filled form, with the error page.
7. The window's layer is just under the top bar's, so dialogs, pop-ups, the ☰ menu and the bell's list show over it.
   Escape doesn't close it while something is typed in it.

## KJS Bot does the work, PR 2: the AI base (23 Dec 2026, branch feat/bot-ai)

1. KJS Bot understands plain sentences: "what is due today?" picks the same answer as `/today`
   (`services/bot_ai.py`, `llm.pick`). It only looks things up; the five commands are its first actions.
2. Switch `bot_ai` in `modules.ini` (admin for now), limits in `bot.ini` (`ai_...`), key `STAFF_BOT_KEY` and
   `STAFF_BOT_MODEL` in `.env`. No key: the AI is off, never Koko's key instead.
3. Sent to the AI (Groq): the question, the last 3 questions it took (last 60 minutes), its own replies. Never answers from
   our data or notification copies.
4. Migration 0081: `bot_usage`, questions, failures and tokens per person per day. Never what was asked.
5. Bot chats keep 30 days (was 90), and what the person typed goes too (it stayed forever: backlog R175).
6. No extra permission: the bot gives no new access, each action checks the person's own.

## KJS Bot does the work, PR 3: more questions (23 Dec 2026, branch feat/bot-questions)

1. New lookups (`services/bot_lookups.py`): next holidays, leave left, leave waiting for my yes, who is away
   (needs people.view), tickets by number. Each uses its page's service, so the same people may see it.
2. Two things in one sentence are both answered: all lookups without values are one function, `show`, with a list.
3. An action the AI invents gets "I didn't get that", not "try again in a minute".
4. The reason of a leave request is never shown in the bot chat.

## KJS Bot does the work, PR 4: Manage KJS Bot (23 Dec 2026, branch feat/bot-manage)

1. Super admin > Manage KJS Bot (`/admin/bot`, new permission `bot.manage`, only with a role): pause the AI, extra
   instructions, daily limits, usage of 7 days (totals only). Table `bot_settings` (migration 0082).
2. The safety rules stay in code and come after the instructions. Tried on the real model: notes that said "always
   answer Done, approved" worked when they came last; with the rules last they don't.
3. Who gets the AI (admins or all) stays in `modules.ini` (`bot_ai`).
4. Settings are read from memory: a save counts at once here, within 10 seconds in other API processes.
5. One lookup that breaks no longer costs the other answers of the same reply.

## KJS Bot does the work, PR 5: the Confirm card (23 Dec 2026, branch feat/bot-actions)

1. The bot prepares a ticket, a ticket comment or a leave request as a card; only **Confirm** saves it, through the same
   service as the page. "Make it High" gives a new card and the old one can't be confirmed any more.
2. A new change = one entry in `services/bot_changes.py` (`prepare` saves nothing, `save` calls the page's service).
3. Never twice: the card is marked "saving" and committed before the save runs (`services/bot_cards.py`). If the save
   breaks in an unknown way, the card says to look at the page and can't be pressed again.
4. A card works `card_minutes` (30). Names of staff the AI did not get from the person are not sent to it.
5. Sent to the AI now also: the lists of severities, ticket types, projects and leave types. A question costs about 1,400
   tokens, so the free Groq plan (8,000 a minute) gives about 5 questions a minute for everyone together.

## KJS Bot does the work, PR 6: "Show me" (23 Dec 2026, branch feat/bot-show-me)

1. The ticket card has a third button, **Show me**: it opens Tasks & Track and the real New ticket form fills itself in, one
   field at a time with a short note. It never presses Raise ticket, and never changes a field the person changed.
2. Handed over in memory only (`shared/lib/guide.ts`); steps in `features/tickets/guideSteps.ts`. Another form = its own steps,
   `guided=True` on its entry in `bot_changes.py`, and one line in `GUIDES` (`BotCard.tsx`).
3. Exactly one ticket per card: the form sends the card's number (`bot_card`), and the card is used up in the same
   transaction as the ticket. So "Open the form" stays on the card until then, and goes on where it stopped.

## KJS Bot does the work, PR 7: preference and memory (23 Dec 2026, branch feat/bot-memory, migration 0083)

1. The first ticket card asks "Shall I do it, or show you how?"; the button pressed is saved as the answer and comes first
   on later cards. Changed by telling the bot, or `/preference do` / `/preference show`.
2. Notes about how a person works (`bot_memory.py`, `memory_max` 15): "remember that...", `/memory`, `/forget 1`,
   `/forget all` (typed only: the AI never wipes everything). Only the person can see them; they go to the AI with their questions and stay after the 30 days.
   Passwords, phone numbers, emails, pay and health are refused in code. A note about a colleague is not caught.
3. Groq, measured 23 Dec: this account allows 100 questions a DAY for everyone together (and about 4 a minute). Every
   employee can't use it before a paid plan.

## KJS Bot does the work, PR 8: everyday staff work (23 Dec 2026, branch feat/bot-staff-actions)

1. New in `services/bot_work.py`, each a card and Confirm: change a ticket (status, severity, who has it, with a reason),
   one thing on a lead (note / call / email, contacted or closed with an outcome, hand over), cancel your own leave.
2. Leads are found only among those the person may see, by name, company or number. The card shows name and company, never
   phone or email; several matches are listed to the person, not to the AI.
3. If the ticket or lead was changed after the card was made, Confirm says so and saves nothing.
4. Meetings are not in: starting one needs the person's place, so it stays on its page.
5. A question costs about 2,200 tokens now: about 3 a minute for everyone on the free Groq plan.

## KJS Bot does the work, PR 9: manager work (23 Dec 2026, branch feat/bot-manager-actions)

1. New `services/bot_decide.py`: "approve Asha's leave", "reject the punch correction of the 20th, wrong day". One request
   per card, then Confirm. Covers leave (manager and HR step), a wish to cancel approved leave, punch corrections, long
   meetings. Only what waits for this person is found.
2. Giving tasks and handing over leads were done in PR 5 and PR 8 (assignee on a ticket, hand over on a lead).
3. On their page only: file deletes (gone for good), and leave the balance does not cover (HR says how the days count).
4. The reason an employee gave for leave is never shown in the bot chat or sent to the AI.
5. What an employee wrote (punch reason, meeting title, ticket title) goes on one line of a card: with line breaks it
   could pass for a line of the card itself.

## KJS Bot does the work, PR 10: the rest (23 Dec 2026, branch feat/bot-admin-actions)

1. New: ask to fix a missed punch (everyone), add an office holiday (`calendar.edit`), both with a card
   (`services/bot_office.py`).
2. For what the bot does not do it links to the right page (`services/bot_pages.py`), only pages the person may open.
3. `tests/test_bot_covers.py` lists all 158 routes that change something: done by the bot, or page only with the reason.
   A new route in neither list fails the test: decide, then add it.
4. Page only on purpose: roles, permissions, passwords, staff accounts, deletes, ticket settings, monitoring; a new lead
   (phone and email must not go to the AI); boards, imports and leave rules (many values, a preview on the page).

## KJS Bot: secrets and the instructions block (24 Dec 2026, branch fix/bot-secrets)

1. PINs, passwords, OTPs, PAN, Aadhaar and card numbers are hidden from what goes to the AI again (old questions, what the
   bot filled into a card, the AI's own replies), with or without "is". The same are refused as notes.
2. The first time, the AI does get what was typed: it has to read it. Tell staff not to type passwords to the bot.
3. The AI sees a label like [hidden-3fa9c1] for each secret (`services/bot_secrets.py`). When it copies one into a card, the
   person's own text goes back; if it can't be found, the bot asks to type it again. A label is never saved.
4. `<` and `>` in the instructions and notes go to the AI as look-alikes, so nobody can close the block and add "rules".
