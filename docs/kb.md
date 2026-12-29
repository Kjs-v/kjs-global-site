# KB: knowledge base

Every word, tool and idea used in this project, explained simply.

How to use it: press Ctrl + F, type the word, and read the short entry.

Each entry has:

   What   what it is, in plain words
   Why    why this project uses it
   Where  where you find it in our code (when it applies)


Sections:

   1. Project words (KJS-specific)
   2. Web basics
   3. Tools on our PC
   4. Backend (Python, FastAPI, database)
   5. Frontend (Next.js, React)
   6. Security and privacy
   7. AI and Koko
   8. Testing
   9. Production and deployment
   10. Ideas and habits
   11. How we learn



===================================================================================================

## 1. Project words (KJS-specific)

### Koko

   What   The AI chat assistant on the public website.
   Why    Answers visitor questions 24/7 from KJS facts and turns interested visitors into leads.
   Where  `backend/app/services/koko_service.py`, `frontend/src/features/koko/KokoChatWidget.tsx`.
          Facts are edited in Admin > Koko.


### Lead

   What   One enquiry from a possible buyer: a form, a gated button (price sheet, sample...), a Koko chat
          form, the private-label builder.
   Why    Every enquiry is saved so no buyer is missed. Each lead has an owner; deadlines run on its ticket.
          One buyer (same phone or email) is one row on the Leads page (`leads.person_id`).
   Where  `lead_service.py`, `lead_person_service.py`, table `leads`, page /employee/leads.


### SLA (service level agreement)

   What   A promised time limit. For us: how fast a ticket must be answered, per severity. Leads had their
          own timers until 13 Dec (memory decision 91).
   Why    Fast replies win B2B orders.
   Where  `config/tickets.ini`, `ticket_sla_service.py`, Settings › Ticket settings.


### Escalation

   What   When a ticket passes its SLA time, it goes up to the next person.
   Where  `ticket_sla_service.py` (job `ticket_watch`).


### Lead outcome

   What   How a lead ended: quote sent, sample sent, order won, not interested, no reply, spam.


### Handover

   What   Passing a lead to a colleague, with a note.
   Where  Employee dashboard, `lead_service.py`.


### Gated actions / gate

   What   Price sheet, spec sheet, sample and quote buttons that ask for a short form first.
          After the first time, the browser remembers the visitor and the next request is one click.
   Why    Browsing stays free (good for Google), but serious requests become leads (decision D3).
   Where  `GatedActions.tsx`, `EnquiryForm.tsx`.


### Offers ticker

   What   A moving strip of offers at the top of the website, set by the admin.
   Where  `OffersTicker.tsx`, Admin > Website.


### Private label / configurator

   What   Private label = KJS makes a product that sells under the buyer's own brand.
          The configurator (private-label builder) lets a visitor pick product, pack, quantity and market.
   Why    Captures detailed requirements. No prices until KJS gives price bands (I3).
   Where  `/private-label` page, `Configurator.tsx`.


### Partner programme

   What   Brokers, retailers or freelancers who bring buyers to KJS. They apply on `/partners`.
   Where  `PartnerForm.tsx`, Admin > Website (applications). Text must be confirmed by KJS (A47).


### Batch / auto-assign

   What   Auto-assign gives each available employee a small batch of records (default 20) to work through.
          When they finish, they get the next one.
   Why    Work is spread fairly and nobody picks only the easy ones.
   Where  `assign_service.py`, `config/assign.ini`, Admin > Auto-assign, Employee > My batches.


### Record

   What   One row of a buyer list imported from Excel or CSV (company, contact, phone, country, category...).
          This is our guess of what "record" means (assumption A1, decision D9).
   Where  Table `buyer_records`, `assign_service.py`.


### Category (of an employee)

   What   The product categories an employee handles (coffee, tea...). Auto-assign only gives them records
          from those categories.


### Availability / "receiving tasks"

   What   An on/off switch each employee controls. Off = no new batches.


### Attendance / check-in / check-out

   What   Employees press Check in and Check out. The server's clock is used, not the phone's.
   Where  `attendance_service.py`, Employee > Attendance, Admin > Team attendance.


### Regularization / missed punch

   What   A request to fix a forgotten check-in or check-out. Someone else approves it.
   Where  Employee > Attendance, Admin > Approvals.


### Shift / late

   What   Working hours: 09:30 to 18:30 IST. Check-in after 09:45 = late (assumption A4).
   Where  `config/app.ini`.


### Working days / holidays

   What   Monday to Saturday, minus the holidays the admin enters. Sunday is off.
   Why    Used by attendance, auto-assign and take-back working days, ticket auto-assign (only P1 at night,
          on Sundays and holidays) and order-board deadlines.
   Where  `calendar_service.py`, Admin > Holidays.


### Order board

   What   One customer order, tracked as steps (for example sourcing, production, packing, quality, dispatch)
          against a final deadline. Has a code like `ABC117-3`, members, tasks and files.
   Where  `board_service.py`, Admin > Order boards, Employee > My order boards.


### Step / step split

   What   A part of an order board with its own planned start and end. The days are split by % or by
          fixed days, counting only working days.


### Threshold alerts (50 / 85 / 100%)

   What   When a step has used 50%, 85% and 100% of its time, its members get an alert, once each.
   Where  `board_service.py`, `config/alerts.ini`, Admin > Alerts.


### Task

   What   A to-do for one employee, with a due date. Can come from a board step, the admin, or yourself.
   Where  `task_service.py`, Employee > Tasks.


### Approvals inbox

   What   One admin page for everything waiting for a yes/no: new staff, missed punches, file deletions.
   Where  Admin > Approvals.


### Audit log

   What   A list of who did what and when. Nobody can edit or delete it (a database trigger blocks it).
   Why    Trust and accountability.
   Where  `audit_service.py`, table `audit_log`, Admin > Audit (pages of `config/audit.ini page_size`).


### Role / permission

   What   A permission is one allowed action, like `leads.view_all`. A role (admin, employee) is a default
          set of permissions. The admin can add extra ones per person.
   Where  `backend/app/core/permissions.py`.


### Notification / bell

   What   An in-app message (the bell icon in the portal), also sent by email when SMTP is set up.
   Where  `notification_service.py`, `Bell.tsx`.


### Phase / Stage

   What   Stage 1 = everything for go-live on 1 Dec 2026 (done). Stage 2 = buyer intelligence and outreach (2027).
          Phase 1 = the 2-week build of all Stage 1 features (26 Oct to 7 Nov).


### Checklist

   What   `docs/checklist.md`, the one list we work from day to day.


### IDs in the backlog (A, B, D, I, M)

   What   A = assumption we made, B = blocker, D = decision, I = input from KJS, M = missing document.
   Where  `docs/backlog.md`.


### Screen IDs (P1, E1...)

   What   Names from the design files. P = public page, E = employee, A = Stage 2 admin screens.
   Where  `memory.md` section 7.


### UAT (user acceptance testing)

   What   KJS staff try the real system and confirm it does what they need, before go-live.


### Go-live

   What   The day the system is switched on for real use: Tue 1 Dec 2026 (done).


### Channel / group chat / DM (KJS Chat)

   What   Channel: a room for a team or topic (`#sales`), needs a name, only the owner manages it.
          Group chat: a quick talk between 3 or more people, always private, any member adds people.
          DM: exactly 2 people, can't be changed. All three share one table; `kind` tells them apart.
   Where  `backend/app/services/chat_service.py`, page `employee/chat`.


### Rejected (sign-up status)

   What   A sign-up an approver turned down, with a reason. The person can't log in; only an admin can
          approve them later.
   Where  `POST /admin/users/{id}/reject`, All approvals > Rejected.


### Job title

   What   A label on a staff member (e.g. "Sales executive"), picked from a list admins can add to. It gives
          no rights: permissions are set separately.
   Where  Table `job_titles`, `GET/POST /admin/job-titles`.


### Update check (/employee/updates)

   What   One small request every 30 s per open tab that returns only counters (bell, approvals, chat, new
          leads). A part of the page reloads only when its number changed.
   Where  `frontend/src/shared/lib/updates.ts`, `GET /employee/updates`.


### IST / UTC

   What   IST = India time (UTC + 5:30). UTC = world standard time.
   Why    We store every time in UTC and show it in IST, so there is never confusion.



### Visible category

   What   A category the public site shows: its own switch is on, and its parent's too (a subcategory
          inside a hidden Confectionery is hidden whatever its own switch says).
   Where  Admin > All Products > Categories on the website; `catalog_service.hidden_slugs`.


### Coffee-only mode

   What   When Coffee is the only top-level category shown, the home page, Google texts, footer and Koko
          talk only about coffee. Show the other categories again and the full site comes back.
   Note   Removed with the old site at the 3 Dec go-live (#192): the new look has no coffee special cases
          (memory decision 71).


### Retired account

   What   A staff row switched off for good: email changed to `removed-<id>@invalid`, Firebase login deleted,
          disabled. The real email is free for a new sign-up.
   Why    Rows can't be deleted (the activity log and about 30 tables point at them), but the person must
          be able to sign up again.
   Where  `backend/app/reset_staff.py` (memory decision 64).


### {product_areas}

   What   A word in Koko's facts that is filled in with the categories shown right now.
   Where  `app/knowledge/kjs_facts.md` or Admin > Koko; `koko_service.build_prompt`.



### Attendance feed / push

   What   How the laptop-monitoring server learns who is at work: it polls our feed every 30 s, and we push to it
          the moment attendance or a person changes.
   Why    Monitoring runs only during working time, so it must know about a check-in at once.
   Where  `services/monitoring_link_service.py`, table `attendance_events` (memory decision 65).


### Auto-out

   What   A forgotten check-out closed for monitoring at shift end + grace, so a laptop isn't tracked all night.
          CRM attendance is not changed.
   Where  Job `monitoring_auto_out`, `config/monitoring_link.ini`.


### Service key

   What   A secret one server sends another (`X-Api-Key`) instead of a person's login.
   Where  `core/service_key.py` (the monitoring feed). Never sent to a browser.


### Open item

   What   Something open on a laptop (an app window or a browser tab), used or not. Shown to admins only.
   Where  Employee Monitoring > One employee > Open apps and tabs.


### Super admin / effective permissions

   What   Super admin: the locked role that always has every permission, the only one with `roles.manage`
          (tech@kjsindia.com). Effective permissions: a person's role's permissions plus their own extras.
   Where  `services/role_service.py`, `effective_permissions()` (memory decision 72).


### Auto Mailing / mail backend (kjs-mail stack)

   What   Staff send bulk emails from their own @kjsindia.com Gmail. The screens are in the portal
          (/employee/mailing); the backend is a separate app on the same server (Docker stack `kjs-mail`, port 8100).
   Where  `frontend/src/features/mailing/`; `/api/mail/*` (memory decision 73).


### Employees window / placed / Can open Employees

   What   The window in the attendance page's bar with the employee and department trees, absences, birthdays
          and Manage. Placed: has a department and reaches the top admin through active, placed managers; the
          rest are "Waiting to be placed". "Can open Employees" is the `people.view` tick.
   Where  `config/people.ini`, module `people` (memory decision 74).



===================================================================================================

## 2. Web basics

### HTTP

   What   The language browsers and servers use. A request (method + address + headers + body) gets a
          response (status + headers + body).


### HTTP methods

   What   GET = read. POST = create. PATCH = change part. PUT = replace. DELETE = remove.


### Status codes

   What   200 ok, 201 created, 400 bad input, 401 not logged in, 403 not allowed, 404 not found,
          409 conflict, 422 invalid data, 429 too many requests, 500 our bug.


### JSON

   What   A text format for data: `{"name": "Omar", "qty": 5000}`. Our API sends and receives JSON.


### API / endpoint / route

   What   API = the set of addresses our backend answers. One address + method = an endpoint (route),
          like `GET /api/v1/employee/leads`.
   Where  `backend/app/api/v1/endpoints/`. Live list: http://localhost:8000/docs


### REST

   What   A common style for APIs: addresses are things (`/leads/5`), methods are actions (GET, PATCH).


### Header

   What   Extra information sent with a request or response, like `x-request-id` or `cookie`.


### Cookie

   What   A small value the browser stores and sends back automatically. Our login is a cookie called
          `kjs_session`.


### localhost / port

   What   localhost = this PC. A port is a numbered door. Our frontend is on 3000, the backend on 8000,
          the test database on 5433.


### Proxy / rewrite

   What   A middleman that forwards requests. Next.js forwards `/api/*` to FastAPI, so the browser only
          ever talks to one address.
   Where  `frontend/next.config.mjs` (rewrites).


### Reverse proxy

   What   A server in front of our app that receives all internet traffic and passes it on (nginx in production).


### CORS

   What   A browser rule that blocks one website from calling another website's API unless allowed.
   Why    Because of the proxy, our browser calls stay on one address, so we barely need CORS.


### URL slug

   What   The readable part of an address: `/products/instant-coffee-3-in-1-stick`.
          Ours never changes when a product is renamed (A51).



===================================================================================================

## 3. Tools on our PC

### Git

   What   Saves the history of our code. Each save is a commit.


### Commit

   What   One saved change, with a message. Example: `feat: complete Phase 1`.


### Branch

   What   A separate line of work. We work on `kjs_v`; Vineet merges it into `main`.


### Push / pull

   What   Push = send commits to GitHub. Pull = get other people's commits.


### Merge / pull request (PR)

   What   Merge = join one branch into another. A PR is a request on GitHub to merge, where it gets reviewed.


### GitHub / gh

   What   GitHub hosts our repo online. `gh` is GitHub's command-line tool.


### .gitignore

   What   A list of files git must never save (`.env`, `node_modules`, `docs/`, storage folders).


### Node.js / npm

   What   Node runs JavaScript outside the browser (needed by Next.js). npm installs JavaScript packages.
   Commands  `npm ci` (install exactly from the lock file), `npm run dev`, `npm run build`, `npm run lint`
             (ESLint), `npm test` (frontend unit tests).


### package.json / package-lock.json

   What   The list of JavaScript packages we use, and the exact versions installed.


### Python

   What   The language of our backend. We use 3.12.


### uv / venv

   What   uv is a fast tool that creates a Python virtual environment (venv) and installs packages.
          A venv is a private folder of packages for one project (`backend/.venv`).


### requirements.txt

   What   The list of Python packages and versions the backend needs.
   Where  `backend/requirements.txt`. The test tools (pytest...) are in `backend/requirements-dev.txt`, which
          includes requirements.txt: install that one on your PC; the production image installs only
          requirements.txt.


### Docker / image / container

   What   Docker packs an app with everything it needs (an image) and runs it the same way on any PC
          (a running image is a container).
   Why    Our test database runs in Docker. Production will run everything in Docker.


### Docker Compose

   What   One file (`docker-compose.yml`) that starts several containers together.
   Command  `docker compose --profile test up -d test-db`


### Docker Desktop / WSL 2

   What   Docker Desktop runs Docker on Windows. It needs WSL 2 (a small Linux inside Windows).


### PowerShell / Git Bash

   What   Two terminals on this PC. Bash commands (like `ls`, `cat`) work in Git Bash.


### make

   What   A tool that turns long commands into short ones (`make test`). Optional, not installed.


### ffmpeg

   What   A tool for video files. We used it to take screenshots from the demo video.


### Headless Chrome

   What   Chrome running without a window, controlled by a script. Our browser e2e test uses it.



### Worktree (git)

   What   A second folder for the same repo, on another branch: `git worktree add <folder> -b <branch>`.
          Lets you work on many PRs at once without switching branches in the main folder.
   Watch  Turbopack can't build through a linked `node_modules` in a worktree; build in the main checkout.


===================================================================================================

## 4. Backend (Python, FastAPI, database)

### FastAPI

   What   The Python framework our API is built with.
   Why    Fast, simple, checks input automatically, and makes the `/docs` page for free.
   Where  `backend/app/main.py`, `backend/app/api/`.


### uvicorn / ASGI

   What   uvicorn is the server program that runs FastAPI. ASGI is the standard they use to talk.
   Command  `.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000`


### Router / service / schema / model

   What   Our four layers for every feature:
             a.  router   reads the request and checks permission (thin, no logic)
             b.  service  does the business rule and writes the audit row
             c.  schema   the shape of the input and output (Pydantic)
             d.  model    the database table (SQLAlchemy)
   Where  `api/v1/endpoints/`, `services/`, `schemas/`, `models/`.


### Depends (dependency)

   What   FastAPI's way to run something before a route, like "who is logged in?" or "may they do this?".
   Where  `backend/app/core/deps.py` (`current_user`, `require_permission`).


### Pydantic

   What   Checks that data has the right shape and types (for example, email must be text).
   Where  `backend/app/schemas/`.


### pydantic-settings

   What   Reads settings from `.env` into a Python object.
   Where  `backend/app/core/config/__init__.py` (`settings`).


### async / await

   What   Lets the server work on other requests while it waits for the database or the internet.


### SQLAlchemy

   What   Lets Python talk to the database with Python code instead of raw SQL. We use version 2, async.
   Where  `backend/app/models/`, `backend/app/core/database.py`.


### asyncpg

   What   The driver that connects SQLAlchemy to PostgreSQL (async).


### PostgreSQL (Postgres)

   What   Our database. Stores users, leads, boards, everything except files.


### Neon

   What   A cloud service that hosts Postgres. Free tier. Sleeps after 5 minutes without use.
   Why    Development database (D15). Production uses Postgres on the Hostinger VPS.
   Note   Ours is in Ohio, so it is slow from India (B10).


### Pooled vs direct URL (Neon)

   What   Pooled URL = shared connections (for the app; prepared-statement cache must be off).
          Direct URL = one real connection (for migrations).
   Where  `.env`: `DATABASE_URL`, `MIGRATION_DATABASE_URL`.


### Connection pool / pool_pre_ping / pool_recycle

   What   The app keeps a few open database connections to reuse.
          pool_pre_ping checks a connection is still alive before using it.
          pool_recycle replaces connections older than 240 seconds.
   Why    Neon drops idle connections. Without these, the first request after a pause failed (fixed 24 Oct).
   Where  `backend/app/core/database.py`.


### Alembic / migration

   What   A migration is a small numbered script that changes the database structure (add a table, a column,
          an index). Alembic runs them in order and writes the last number it ran into the database
          (table `alembic_version`), so each one runs once. `upgrade head` = run every newer one;
          `downgrade 0016` = undo back to 0016; `current` = which number this database is at.
   Why    The code and the database must match: new code that reads a new column fails on a database that
          hasn't run that migration yet. So migrate first (or together), then start the new code.
   Rule   One migration per change. Never edit one that has already been applied. Ours only add things where
          possible, so undoing them loses no data. Take the next free number and tell the other person at once
          (two branches with the same number clash). Before a real database: a backup (Neon: a branch).
   Watch  Which database does it hit? Alembic uses `MIGRATION_DATABASE_URL` first, and `.env` points it at
          Neon. For a local check set BOTH `DATABASE_URL` and `MIGRATION_DATABASE_URL` to the local database,
          then run `current` first. The tests set both for you.
   Command  `cd backend` then `.venv/Scripts/alembic upgrade head`
   Where  `backend/alembic/versions/` (0001 to 0026; next free: 0027). Two heads: see "Migration head".


### Table / column / row

   What   A table is like a sheet. Columns are fields. Rows are the entries.


### Primary key / foreign key

   What   Primary key = the unique id of a row. Foreign key = a column pointing to a row in another table.


### Index / unique index

   What   An index makes searching fast. A unique index forbids duplicates (we use it so an alert is sent once).


### JSONB

   What   A Postgres column type that stores JSON. We use it for lists like an employee's categories.


### Transaction

   What   A group of database changes that all succeed or all fail together.
   Why    The audit row is written in the same transaction as the change it describes.


### Trigger

   What   Code inside the database that runs automatically on a change. Ours blocks edits to the audit log.


### FOR UPDATE SKIP LOCKED

   What   A database instruction: "lock these rows for me, and skip rows someone else has locked".
   Why    Two auto-assign runs can never hand the same record to two people.
   Where  `assign_service.py`.


### Advisory lock

   What   A named lock in Postgres. Our background loop takes one so only one copy runs the jobs at a time.
   Where  `backend/app/jobs/runner.py`.


### Background jobs / jobs loop

   What   Work that runs on its own every minute: ticket checks (`ticket_watch`), board alerts, auto-assign, sending emails.
          Runs inside the API process, only 08:00 to 21:00 IST, Monday to Saturday.
   Where  `backend/app/jobs/runner.py`, `config/app.ini` (`jobs_*`).


### seed

   What   A script that fills a fresh database with the basics: categories and the first admin.
   Command  `.venv/Scripts/python -m app.seed`


### .env / environment variables

   What   Settings that change between computers, including secrets (database password, API keys).
          Never committed. `.env.example` shows every key with fake values.


### config/*.ini / cfg() / live reload

   What   Files with tunable values (ticket deadlines, batch size, feature on/off, log levels).
          Edit and save, and the app uses the new value within about 3 seconds, no restart.
          `cfg()` is how the code reads them, at the moment it needs them.
   Override  An env var like `KJS__LEADS__HUB_PAGE_SIZE=50` beats the file.
   Where  `config/`, `backend/app/core/config/ini.py`, Admin > Settings shows where each value came from.
   Rule   One file per feature (decision 56). Read the value with `cfg()` when you use it: a copy in a
          module constant would never change.


### Config bounds (min / max on a setting)

   What   The smallest and biggest value a setting may take, e.g. `body_max` 100 to 20,000. A value outside
          them is refused and the last good config stays, so a typo can't break a feature.
   Where  `Field(ge=..., le=...)` on each key in `backend/app/core/config/ini.py`.


### me.limits

   What   Limits the portal checks while you type (message length, complaint word minimums, chat page size),
          sent by the server in `/auth/me` from `config/*.ini`. The frontend keeps only a fallback number,
          so there is one source of truth. An open tab sees a change after a reload; the server checks
          every request anyway.
   Where  `portal_limits()` in `backend/app/api/v1/endpoints/auth.py`; `PortalLimits` in `frontend/src/shared/lib/api.ts`.


### Feature flag

   What   An on/off setting for a feature (offers ticker, WhatsApp button, Koko), with no code change.
   Where  `config/features.ini`.


### Logging / JSON logs

   What   Every important event is written as one line of JSON, with time, level, message and request ID.
   Why    Easy to search later ("show me everything for request abc123").
   Where  `backend/app/core/logs.py`, `config/logging.ini`.


### Request ID

   What   A random id given to each request. It appears on every log line and in error messages.
   Why    A user can send us the id from an error, and we find exactly what happened.
   Where  `RequestContextMiddleware` in `logs.py`, header `x-request-id`.


### Masking

   What   Hiding emails, phone numbers and secrets in logs (`v***@kjsindia.com`).


### Error shape

   What   Every error from our API looks the same: `{code, message, details, request_id}`.
   Where  `backend/app/core/errors.py`.


### Middleware

   What   Code that runs on every request before and after the route (for example, adding the request ID).


### Rate limit

   What   A cap on how often someone can do something (5 enquiries per hour per visitor, 10 wrong logins).
   Why    Stops spam and password guessing.
   Where  `backend/app/core/rate_limit.py`, `config/app.ini`.


### httpx

   What   A Python package for calling other websites' APIs (Groq, WhatsApp).


### openpyxl

   What   A Python package that reads and writes Excel files. Used for buyer-list import and exports.


### phonenumbers

   What   A Python package that checks and formats phone numbers.


### python-multipart

   What   Lets FastAPI receive file uploads and forms.


### SMTP / smtplib

   What   SMTP is the standard way to send email. `smtplib` is Python's built-in tool for it.
   Where  `notification_service.py`, `.env` (`SMTP_*`).


### File storage / storage driver

   What   Where uploaded files go. `local` = a folder on disk. `r2` = Cloudflare R2.
          The database keeps only the file's key, name, size and owner.
   Where  `backend/app/core/storage.py`, `.env` (`STORAGE_DRIVER`).


### Cloudflare R2 / S3

   What   R2 is Cloudflare's file storage. It speaks the same language as Amazon S3. No download fees.


### SigV4 / presigned URL

   What   SigV4 = the signing method S3 and R2 use to prove a request is allowed.
          A presigned URL = a link to a private file that works for a few minutes only.
   Why    We wrote the signing ourselves (no new package) and checked it against Amazon's own example.
   Where  `storage.py` (`sigv4_presign`).


### Banker's rounding / half-up

   What   Python's `round(2.5)` gives 2 (banker's rounding). People expect 3 (half-up).
   Where  We use half-up for board %.


### Superuser (Postgres)

   What   A database user that may do anything: change any table, read server files, even run commands on
          the database server. Our `kjs` user is one.
   Why    The running app should never hold its password (codeReview CR11). See "Least privilege".


### Circular import

   What   Two Python files that import each other, directly or through others. The second one gets the first
          while it is only half loaded, and crashes with "partially initialized module".
   Where  Fixed 7 Nov: `app/jobs/__init__.py` imports nothing now (memory decision 31). `tests/test_imports.py`
          imports each entry point alone, because the normal tests can't see this.


### Union-find (grouping)

   What   A way to put items into groups when "same group" can go through a third item (A matches B, B matches C:
          all three together). Each item points to its group's first item.
   Where  `group_contacts` in `lead_service.py`: leads with the same phone or email are one contact.
### Optimistic locking / version check

   What   Instead of locking a record while someone edits it, the page remembers which version it started from
          and sends it back when saving. If someone else saved in between, the save is refused (409) instead of
          silently undoing their change.
   Where  Order board plan editor: `plan_version` (`board_service._plan_version`).
### Partial update (PATCH)

   What   Only the fields sent change; the rest stay as they are. "Send the whole form" can undo another
          person's change made in between.
   Where  Products, offers, accounts (`exclude_unset`, `OfferPatchIn`, `UserPatchIn`).


### WebSocket

   What   A connection that stays open between the browser and the API, so the server can push news at
          once (a new chat message) instead of the browser asking again and again.
   Why    Live chat. Sending still uses normal requests; the socket only pushes events.
   Where  `WS /api/v1/chat/ws`, `useChatSocket` in `frontend/src/features/chat/chat.ts`, nginx chat block.


### Presence (chat status dot)

   What   The dot on a chat profile icon: online (chat page open), on break (open break today), offline.
   Why    So people see who can answer now (memory decision 93).
   Where  `services/chat_sidebar.py`, GET /chat/presence, the live `presence` event.


### Draft file (chat)

   What   A file uploaded in the message box but not sent yet. Only its owner sees it; sending moves it to the chat.
   Where  `services/chat_files.py` (file owners `chat_draft` and `chat`).


### KJS Bot

   What   Your own chat with the portal's assistant. Every new notification is posted there again, and you can ask it things
          or have it do work ("raise a ticket"): it shows a card, and only Confirm saves it. Also the round button at the
          bottom right.
   Where  `services/bot_*.py`, chat kind `bot`, `config/bot.ini` (memory decisions 96 and 107).


### Sent once

   What   A record that a reminder or summary already went to a person ("punch_in:2026-12-15"), so it never goes
          twice, even if the job runs twice at once.
   Where  table `sent_once`, `reminder_service.sent_once` (memory decision 95).


### Assignee and members (ticket)

   What   The assignee is the one person who does the ticket (or nobody yet). Members are everyone else linked to it:
          they get the bells, but the ticket isn't in their "Mine".
   Where  `tickets.assignee_id`, table `ticket_assignees` (memory decision 98).


### Leave ledger

   What   The list of every leave day given, taken or ended. Rows are only added, never changed; the balance is their sum.
   Where  table `leave_ledger`, `backend/app/services/leave/` (memory decision 102).


### Advance leave

   What   Leave taken before the days are earned. The balance goes below 0 and the next days given fill it.
   Where  HR allows it when deciding a request, if the policy does (memory decision 102).


### Office TV screen

   What   The page a TV on the wall shows: today's numbers, sales, support, who works on what, and pop-ups. The TV has
          its own key and is not a user.
   Where  page `/screen`, `/admin/screen`, `config/screen.ini` (memory decision 97).


### Agent lead / Lead finder

   What   A buyer found by the lead platform (a separate project), not typed in or imported. Staff work it on the Lead finder
          page; "Send to portal" makes it a buyer record. `external_key` ("la:<id>") is its number there, so it can't come in twice.
   Where  page `/admin/lead-harvest`, `config/lead_agent.ini` (memory decision 119).


### Gateway

   What   A route of ours that passes a call on to another system and adds who is asking. The browser never talks to that system.
   Where  `services/lead_harvest_service.py`, `/api/v1/lead-harvest/` (memory decision 119).


### Daily idle limit

   What   A laptop locks when its idle time in one day adds up to 75 minutes, then again after every 15 more.
   Where  the monitoring server's config, `lock.idle_daily_limit_min` (memory decision 117).


### Install link (laptop)

   What   The link that connects a new laptop to monitoring. It works for a chosen time, or never expires, and can be cancelled.
   Where  Employee Monitoring > Laptops (memory decision 117).


### Meeting / MoM

   What   A meeting that counts as work time, with no tracking. MoM = minutes of the meeting, what was said and decided.
          Switched off since 29 Dec.
   Where  `config/meetings.ini`, `modules.ini meetings` (memory decision 117).


### Form draft

   What   What you typed in a form but did not send, kept in this browser for 8 hours. Not a chat's draft file.
   Where  `shared/lib/useDraft.ts`, `useFormDraft.ts`, `portal.ini draft_hours` (memory decision 110).


### Quiet mention

   What   A mention from a chat you muted: it is in the bell, but there is no chime and the bell doesn't shake.
   Where  `quiet` in GET /employee/notifications (memory decision 94).


### Hub (chat)

   What   A list in the API's memory of who is connected right now, with `push(user_ids, event)` and
          `kick(user_id)`. Works with one API process only.
   Where  `backend/app/services/chat_hub.py`.


### Cursor pagination

   What   "Give me 50 messages before message 1234" instead of "page 3". New messages arriving don't shift
          the pages, so nothing is shown twice or skipped.
   Where  `GET /chat/channels/{id}/messages?before=&after=&limit=`.


### Soft delete

   What   The row is marked deleted (`deleted_at`) instead of removed, so history and order stay intact.
   Where  Chat messages ("message deleted"), files.


### Migration head (two heads)

   What   The newest migration. Each one names the one before it (`down_revision`). If two branches both
          build on the same one, there are two heads and `alembic upgrade head` stops.
   Rule   The PR merged second changes its `down_revision` to the other's last one. Check: `alembic heads`
          shows one.










### Traceback

   What   Python's report of the chain of function calls that led to an error. Read it from the bottom up.
   Where  The uvicorn terminal, or `docker compose ... logs backend` on the VPS. See `debugging.md`.


### Deadlock

   What   Two transactions each hold a row lock the other is waiting for, so neither can go on. Postgres
          stops one with an error. Avoid it by always locking in the same order (e.g. person, then lead).


### RLock (re-entrant lock)

   What   A lock the same thread can take again while it already holds it (Python `threading.RLock`). A plain
          `Lock` taken twice by one thread waits for itself for ever (a deadlock).


### now() in Postgres

   What   `now()` gives the time the transaction started, not the moment of the write. Every row written in
          one transaction gets the same time. For the real clock time use `clock_timestamp()`.


### Savepoint

   What   A mark inside a transaction you can roll back to without losing the whole transaction
          (`async with db.begin_nested()`). Used so one failed step doesn't undo the rest
          (e.g. `break_service.py`).


===================================================================================================

## 5. Frontend (Next.js, React)

### Next.js

   What   A framework on top of React for building websites. Renders pages on the server for speed and Google.
   Where  `frontend/`.


### App Router

   What   Next.js's way of mapping folders to addresses: `app/products/[slug]/page.tsx` = `/products/anything`.


### page.tsx / layout.tsx

   What   page = the content of one address. layout = the frame around pages (header, footer, sidebar).


### Route groups `(public)`, `(employee)`, `(admin)`

   What   Folders in brackets group pages without changing the address.


### [locale]

   What   The language part of the address. Hidden while we are English-only (A38).


### React / component

   What   React builds screens from components: small reusable pieces (a button, a form, a table).


### Server component / client component / "use client"

   What   Server components run on the server and send ready HTML (good for Google).
          Client components run in the browser and handle clicks; they start with `"use client"`.


### State / useState / useEffect

   What   State = values a component remembers (form text, open/closed).
          useEffect runs code after the screen shows (for example, loading data).


### useTransition

   What   A React tool that marks an update as "can wait" and tells you while it is still running (isPending).
   Why    After logging in, the page change runs inside it, so the spinner stays on exactly until the next page
          has opened, with no flash back to "Log in". (With a time limit: a stalled page change gives the form back.)
   Where  `frontend/src/app/[locale]/(auth)/employee/login/page.tsx`.


### Spinner / Loading

   What   Spinner: a small spinning ring. Loading: the spinner with the word "Loading…", what a staff page shows
          while its data comes. Both still for visitors who ask their system for reduced motion.
   Why    One look everywhere, and a loading state is never silent text that looks stuck.
   Where  `frontend/src/shared/ui/Spinner.tsx`, `frontend/src/shared/ui/Loading.tsx`.


### Unit test / `npm test` (frontend)

   What   A small test of one function on its own (no browser, no server). Ours use Node's built-in test runner.
   Why    Fast, and they run in CI on every PR: e.g. `safeNext` refusing "/..//evil.com", `api()` turning an
          unreadable answer into an error.
   Where  `frontend/tests/lib.test.mjs`, and `frontend/tests/boundaries.test.mjs` (checks the feature-folder
          import rules, `frontend/CLAUDE.md` item 6); run `npm test` in `frontend/`.


### Open redirect

   What   A link on our site that sends people on to ANOTHER website chosen by whoever made the link. Used for
          phishing: after a real login, staff land on a fake "log in again" page.
   Where  `safeNext` in `frontend/src/shared/lib/safe-url.ts` only allows paths on our own site.


### Time limit (timeout) / AbortController

   What   Giving up on a request after a set time. AbortController is the browser's way to cancel a fetch.
   Why    A server can take a request and never answer: without a limit, the screen waits forever. `api()` takes
          an optional `timeoutMs` and then fails like any other error (code "timeout").
   Where  `frontend/src/shared/lib/api.ts`; used by the login page and the portal frame (`PortalShell.tsx`).


### TypeScript

   What   JavaScript with types. It catches mistakes before the code runs.
   Command  `npx next typegen`, then `npx tsc --noEmit` (type check). On a fresh clone, skipping the first
            one shows type errors that aren't real.


### Tailwind CSS

   What   Styling by small class names in the HTML: `px-4 text-sm font-bold`.
   Where  `frontend/tailwind.config.ts`.


### next-intl

   What   Handles languages (translations, locale in the address).


### fetch cache / revalidate

   What   Next.js remembers results of server fetches. Ours are cached 60 seconds (A37).
   Warning  Next.js caches by address + headers. Adding a different header each time turns the cache off.


### Turbopack

   What   The new, faster bundler inside Next.js (turns our TypeScript into what the browser runs).
          Default for `npm run dev` and `npm run build` since Next.js 16.


### Async params (Next.js 15+)

   What   A page's `params` (like the `slug` in `/products/[slug]`) is now a Promise.
          Server pages: `const { slug } = await params;`. Client pages: `const { code } = use(params);`.
   Where  The 6 `[slug]` / `[code]` pages and `app/[locale]/layout.tsx`.


### Peer dependency

   What   A package saying "I only work with these versions of X". `lucide-react` 0.395 said "React 16 to 18",
          so npm refused React 19 until we removed it (26 Oct).


### npm audit

   What   Checks installed packages against known security problems. Read each finding: who uses the
          package, and can a visitor reach it? (Our Tailwind finding is build-time only, backlog B15.)


### Next.js middleware (proxy)

   What   Runs before a page. Ours sends logged-out users from `/employee` and `/admin` to the login page.
          Next.js 16 renamed it "proxy": same job, new file name.
   Where  `frontend/src/proxy.ts` (was `middleware.ts`).


### replaceState in Next 16

   What   Changes the address in the browser bar without a new history entry or a reload (for a filter or a
          tab kept in the address). Next 16 watches it so `useSearchParams` stays in step, but only when the
          first argument is `null`: `window.history.replaceState(null, '', url)`. Passing
          `window.history.state` makes Next skip its own update, and its router later writes the old address
          back. Found in the review of #39 (memory decision 80).
   Where  `app/[locale]/(admin)/admin/users/page.tsx` (the tab), `features/leads/LeadsTable.tsx` (filters).


### generateMetadata

   What   Sets the page title and description that Google shows.


### SEO

   What   Search engine optimisation: making Google find and rank our pages. Server-rendered pages,
          unique titles, a sitemap, robots.txt, JSON-LD, fast pages.


### sitemap.xml / robots.txt

   What   sitemap = list of our pages for Google. robots = which pages search engines may visit.
   Where  `frontend/src/app/sitemap.ts`, `robots.ts`.


### JSON-LD

   What   Hidden structured data on a page that tells Google "this is a company / product".


### localStorage

   What   A small store inside the visitor's own browser. We keep the visitor's form details there so they
          don't fill the form twice (A44). It never leaves their browser on its own.


### next build / NEXT_DIST_DIR

   What   `npm run build` makes the production version. `NEXT_DIST_DIR` changes the output folder
          (the e2e test uses `.next-e2e` so it doesn't touch yours).


### Unused packages (cleanup)

   What   `package.json` still lists packages from the starter repo that no code uses: zod, recharts, axios,
          date-fns, lucide-react, Radix UI, clsx, tailwind-merge, class-variance-authority.
   Note   Removing them is a cleanup to ask about first.


### loading.tsx (streaming)

   What   A file next to a page that Next.js shows at once while the real page is still loading. The answer
          starts with "200 OK" straight away, so a later crash can't change the status code.
   Why    Health checks that look only at the status code can't see a broken page (codeReview CR2).
   Where  `app/[locale]/(public)/(home)/loading.tsx`.


### error.tsx / not-found.tsx

   What   Files Next.js shows when a page crashes (error.tsx) or doesn't exist (not-found.tsx).
   Why    Without them, visitors get Next's bare default page with no header or contact details (codeReview CR4).


### AbortSignal.timeout

   What   `fetch(url, { signal: AbortSignal.timeout(8000) })` gives up after 8 seconds instead of waiting forever.
   Why    A slow API shouldn't freeze our public pages (codeReview CR4). It turns off Next's fetch
          de-duplication, so see "React cache()".


### React cache()

   What   Wraps a server function so that, inside one page render, a second call with the same arguments
          reuses the first answer.
   Why    Stops a page calling the API twice for the same data (codeReview CR4).


### aria-live

   What   An attribute that tells screen readers to read out new text when it appears in that area, like a
          new chat reply. `polite` waits until the reader has finished what it is saying.
   Why    Koko replies aren't announced to blind visitors today (codeReview CR26).


### sr-only

   What   A Tailwind class that hides text on screen but keeps it for screen readers.
   Why    Our home page's only `h1` is sr-only (codeReview CR31).


### requestAnimationFrame / scrollend

   What   `requestAnimationFrame(fn)` runs `fn` just before the browser paints the next frame, so at most
          once per frame. `scrollend` is an event that fires once when scrolling stops.
   Why    Cheaper ways to react to scrolling than doing work on every scroll event (codeReview CR32).


### IntersectionObserver

   What   A browser feature that tells our code when an element comes into view (or leaves it), without
          checking on every scroll.
   Why    `Reveal.tsx` uses it to fade sections in as you scroll.
   Where  `frontend/src/shared/ui/Reveal.tsx`.


### getBoundingClientRect

   What   Asks the browser where an element is on screen right now (top, left, width, height).
   Why    Cheap once, but calling it for many elements on every scroll event can make scrolling jerky (codeReview CR32).


### createPortal

   What   A React function that draws a component somewhere else in the page (usually at the end of `<body>`)
          while it still belongs to its parent in the code.
   Why    Popups like the enquiry form must not be trapped inside a parent with a transform or overflow.


### inert (attribute)

   What   An HTML attribute that makes a part of the page unclickable and skipped by the keyboard and screen readers.
   Why    Used for the parts of the page behind an open popup, or for hidden carousel slides.


### CSS :has()

   What   A CSS selector that styles an element based on what it contains, for example a card that has a
          checked box inside it.


### Capture-phase listener

   What   An event listener added with `{ capture: true }`. It runs on the way down to the clicked element,
          before normal listeners, so it sees the click first.
   Why    Lets a global handler (like the page progress bar) see a click even when a component stops it.


### next typegen

   What   A Next.js command that writes the type files for our routes. Run it before `npx tsc --noEmit`
          on a fresh clone, or type checking shows errors that aren't real (codeReview CR33).


### Catch-all route [...rest]

   What   A Next.js folder name like `[...rest]` that matches any path not matched by another page.
   Why    A way to send unknown URLs to our own 404 page (codeReview CR4). Where it sits decides which
          `not-found.tsx` is used.


### dvh (CSS unit)

   What   "Dynamic viewport height": 100dvh is the visible screen height, even when a phone's address bar
          shows or hides.
   Why    Stops popups being taller than a phone held sideways (codeReview CR26).


### Combobox / listbox

   What   A search box with a list under it that you move through with the arrow keys. The roles `combobox`
          and `listbox` tell screen readers what it is.
   Why    The phone code and country pickers (search 245 countries by name or code).
   Where  `frontend/src/shared/ui/CountryPicker.tsx`.


### Saved value vs label

   What   The value the database keeps (`broker`) vs the words people see ("Referral partner").
   Why    Changing only the label needs no migration and old rows still match.
   Where  `frontend/src/features/partners/partners.ts`, `content_service.PARTNER_LABELS`.


### Partial update (PATCH)

   What   An edit that sends only the fields that changed; the server leaves the others alone
          (`model_dump(exclude_unset=True)` in Pydantic).
   Why    Two tabs or a script can't undo each other's changes by sending old values back.
   Where  `ProductPatchIn` in `backend/app/schemas/catalog.py`, `catalog_service.update_product`.


### datetime-local input

   What   A date-and-time box with no time zone. `new Date(value)` reads it in the computer's own zone, so a
          laptop set to another zone saves the wrong time.
   Where  Our task forms add `:00+05:30` to read it as IST (memory decision 29).


### sessionStorage

   What   Like localStorage, but only for this browser tab, and gone when the tab closes.
   Where  The "Let's connect" popup (`kjs-connect`) and the Website
          insights visit id (`kjs_visit`).
### Website insights / tracker

   What   A small script on the website that notes what visitors do (pages, searches, button clicks) and sends
          it to our API every few seconds. Ours keeps no cookie, no IP and no name.
   Why    To see which products and searches matter to buyers (Reports > Website insights).
   Where  `frontend/src/shared/lib/insights.ts`, `SiteTracker.tsx`; backend `site_insights_service.py`.


### Visit id

   What   A random code made by the browser for one tab, kept in sessionStorage. It lets us count visits
          without knowing who anyone is.


### Referrer

   What   The page a visitor came from (Google, another site). We keep only the site's name, never the full
          link (it can carry what someone searched for).


### Robot (bot)

   What   A program that opens web pages by itself, like Google's crawler. We spot them by their browser name
          (`bot_words` in `site_insights.ini`) and don't count them.


### keepalive (fetch)

   What   An option that lets a browser request finish even after the page is closed. Limited to 64 KB, so
          our tracker uses it only when the tab is closing.


### Funnel

   What   Steps a customer goes through (viewed -> added -> sent), counted to see where people drop off. Each
          step must count only people who did the step before, or the numbers mislead.


### site-shell / keep-light

   What   `site-shell` is the website's outer box: dark-mode colours apply only inside it, so the staff portal
          never turns dark. `keep-light` is a class for blocks that stay light in dark mode (the hero).
   Where  `frontend/src/app/globals.css`, `app/[locale]/(public)/layout.tsx`.


### Pillow

   What   A Python library for pictures. We use it to shrink website uploads, turn phone photos upright and
          remove hidden data (GPS position, camera).
   Where  `backend/app/services/image_shrink.py`; limits in `site_ui.ini` (`image_max_px`, `image_quality`).


### Lead source `website_offer`

   What   Leads from the "Get your offer" form on the home page: phone and consent only, name optional.
          Shown as "Website offer" in Leads and Reports.


### SheetJS (`xlsx`) / mammoth

   What   SheetJS reads Excel and CSV files in the browser; mammoth turns a Word .docx into HTML.
   Why    File preview on order boards. Both load only when such a file is opened (dynamic import).
   Note   SheetJS from cdn.sheetjs.com 0.20.3: the npm copy (0.18.5) is old and has known security bugs.
   Where  `shared/ui/FilePreview.tsx`.


### Text encoding (UTF-8)

   What   How letters are stored as bytes. UTF-8 covers every language (₹, Hindi). Reading UTF-8 bytes as an
          older encoding (Latin-1) turns them into junk like `à¤`.
   Where  CSV preview decodes the file as UTF-8 first (`FilePreview.tsx`).







### Stack trace

   What   The JavaScript version of a traceback: the list of functions that were running when the error happened.
   Where  The browser Console tab and the `npm run dev` terminal. See `debugging.md`.


### Feature folder / front door

   What   Each feature's frontend code lives in `frontend/src/features/<name>/`; its `index.ts` (the front door)
          lists what other code may use. Layers go one way: app → shells → features → shared.
   Why    A new feature is a new folder, and one feature can't reach into another's private files.
   Where  `frontend/CLAUDE.md` item 6; checked by `frontend/tests/boundaries.test.mjs`.


### Design tokens

   What   The site's colours, fonts and shapes as CSS variables in one file. A restyle changes the values, not
          the pages.
   Where  `frontend/src/shells/site/tokens.css` (scoped to `.site-new`).


### PageBlocks / Website builder

   What   The website draws a page from the saved list of sections (order, on / off) in Admin > Website builder.
          An unknown or empty list falls back to a default, never a blank page.
   Where  `features/website-builder/`, `services/site_builder_service.py`.


### Server-Sent Events (SSE)

   What   A long-open request on which the server keeps sending small messages to the browser (one way, unlike a
          WebSocket).
   Where  `GET /api/v1/monitoring/stream`: open tabs hear about monitoring alerts at once.


### ESLint / lint warning vs error

   What   A tool that reads our code (without running it) and points out likely bugs and bad habits. An error
          fails `npm run lint` and CI; a warning is only shown.
   Why    Catches things like reading the clock while drawing a page, before they become bugs.
   Where  `frontend/eslint.config.mjs`, `npm run lint` (memory decision 76).



===================================================================================================

## 6. Security and privacy

### Authentication vs authorisation

   What   Authentication = who are you (login). Authorisation = what may you do (permissions).
          401 = not logged in. 403 = logged in but not allowed.


### Session / session token

   What   After login we create a long random token, store only its hash in the database, and put the
          token in a cookie. Logout deletes the row.
   Where  `auth_service.py`, table `user_sessions`.


### httpOnly / Secure / SameSite cookie

   What   httpOnly = JavaScript can't read it. Secure = sent only over HTTPS. SameSite = not sent by other sites.


### Hash

   What   A one-way fingerprint of some data. You can't get the original back.
          We hash session tokens and visitor IPs.


### scrypt

   What   A slow, safe way to hash passwords, built into Python (`hashlib.scrypt`).
   Why    Slow on purpose, so guessing passwords takes forever. No new package needed.
   Where  `backend/app/core/security.py`.


### HMAC signature

   What   A stamp made from a message and a secret both sides know. If the message is changed, or the secret is wrong, the
          stamp doesn't match and the call is refused. The time is in it too, so an old call can't be sent again later.
   Where  calls between the portal and the lead platform, `LEAD_AGENT_SECRET` (memory decision 119).


### CSRF

   What   An attack where another website makes your browser do something on our site using your cookie.
   Fix    Every write request must carry the header `x-requested-with`. Other sites can't add it.
   Where  `deps.py`.


### XSS

   What   An attack that runs someone else's JavaScript on our page. httpOnly cookies limit the damage.


### Honeypot

   What   A hidden form field. People don't see it and leave it empty; bots fill it, so we drop those.


### Turnstile

   What   Cloudflare's free "are you human" check. Planned for production (A31).


### Client IP / X-Forwarded-For / CF-Connecting-IP

   What   Behind a proxy, the server sees the proxy's address, not the visitor's. Proxies add the real IP
          in a header: `X-Forwarded-For` (nginx, Next.js) or `CF-Connecting-IP` (Cloudflare).
   Rule   We trust these headers only when the request comes from our own machine or network.
   Why    Without this, all visitors shared one rate limit (bug found 24 Oct).
   Where  `deps.py` (`client_ip`). Assumption A45.


### Secrets / rotate

   What   Passwords and keys. Rotate = replace with a new one and cancel the old one.
          The Groq key and Neon password must be rotated before go-live (B9).


### DPDP Act 2023

   What   India's data protection law. Collect only what we need, ask for consent, allow deletion.
   Where  Consent tick on every public form; IPs stored only as hashes.


### Prompt injection

   What   A visitor writes "ignore your rules and..." to trick the AI. We treat visitor text as data, not orders.
          The chat must also start and end with the visitor's message (a fake "Koko said" first turn is refused).


### Brute force / account lockout

   What   Guessing a password by trying thousands. We lock an email for 15 minutes after 10 wrong passwords,
          and refuse even the right password while locked (otherwise guessing never stops).
          Plus 30 tries per IP per 15 minutes, for guessing across many emails.
   Where  `auth_service.login`, `core/rate_limit.py`.


### Timing attack / user enumeration

   What   Learning which emails have accounts from how a page answers or how long it takes.
          Login runs the slow password check even for unknown emails, so both take the same time.


### Privilege escalation

   What   Getting more rights than you were given, e.g. using `staff.approve` on your own account.
          Rule now: nobody changes their own account; only an admin touches an admin; a non-admin approver
          only approves new sign-ups and only gives permissions they have.


### IDOR (insecure direct object reference)

   What   Changing an id in a request (`/leads/41` → `/leads/42`) to reach someone else's data.
          Every service checks ownership or membership, not only the permission.


### XSS via javascript: links

   What   `<a href="javascript:...">` runs JavaScript as our site when clicked. Links from data (offers) must be
          `/our-page` or `https://...`.
   Where  `SafeLink` in `schemas/common.py`, `safeLink()` in `frontend/src/shared/lib/safe-url.ts`.


### Open redirect

   What   A link like `/employee/login?next=//evil.com` that sends a person to another site after login
          (a fake "log in again" page). We only follow `next` to a page on our own site.
   Where  `safeNext()` in `frontend/src/shared/lib/safe-url.ts`.


### Header injection

   What   A line break in a name ("Bob\r\nBcc: ...") ending up in an email header. We collapse all line breaks
          in names (`OneLine` in `schemas/common.py`) and in notification titles.


### Content-Security-Policy (CSP)

   What   A header that tells the browser which scripts, images and connections a page may use. Even if an
          attacker gets HTML onto a page, scripts from other sites won't load and data can't be sent elsewhere.
   Where  `deploy/nginx/security-headers.conf`. Tested: no browser errors on our pages.


### Least privilege (database user)

   What   The app connects as `kjs_app`, which may only read and write rows. The owner `kjs` runs migrations
          and backups. So bad SQL can't drop tables, edit the audit log, or run server commands.
   Where  `deploy/db/grants.sql`, `deploy/db/init-app-user.sh`.


### umask

   What   Linux setting for the permissions of new files. `umask 077` in `backup.sh` makes backups readable only
          by their owner (they hold password hashes and customer data).


### Zip bomb

   What   A small file that unpacks to gigabytes (an .xlsx is a zip). We check the unpacked size (max 60 MB)
          before opening an import, and read at most 5000 rows and 30 columns.
   Where  `assign_service.read_rows`.


### Decompression bomb

   What   A small image file that opens into a giant picture to use up the server's memory. Like a zip bomb,
          but for images. Pillow refuses images above a pixel limit.
   Where  Planned with photo resizing (backlog R43).


### Magic bytes

   What   The first few bytes of a file, which show its real type whatever its name says (a PDF starts
          with `%PDF`). We check uploads by name only for now (backlog R9).


### EXIF

   What   Extra data inside a photo: camera, date, and sometimes the GPS location where it was taken.
   Why    We remove it from uploaded photos (profile and chat pictures), so we don't publish where a photo was
          taken (backlog R43).


### Race condition / row lock (FOR UPDATE)

   What   Two requests at the same moment both read "not done yet" and both act (two batches, two owners,
          duplicate tasks). `SELECT ... FOR UPDATE` locks the row until commit; the second request waits and
          then sees the new state.
   Where  leads (`_lead_for(lock=True)`), batches, board steps, regularizations, file delete decisions.


### 409 Conflict

   What   The answer for "already done / already exists". A double click that hits a database unique rule now
          gets 409 with "please refresh", not a 500 "server error".
   Where  `IntegrityError` handler in `core/errors.py`.


### Cost cap (LLM budget)

   What   A daily limit on AI calls for all visitors together (2000), so nobody can run up the bill from many IPs.
   Where  `config/koko.ini` (`daily_limit`), `koko_service._within_daily_budget`.


### Dependency advisory / CVE

   What   A published security hole in a package version (a CVE number). We check versions against them and
          update. 25 Oct: FastAPI 0.129.2 / Starlette 0.52.1 / python-multipart 0.0.32 fixed upload DoS holes.


### Heartbeat (jobs health)

   What   The background jobs loop writes down the time of each finished round. `/api/health/ready` fails
          (503 "jobs_stalled") if that time is too old, so an uptime check notices stopped emails / alerts.
   Where  `runner.last_tick`, `runner.loop_is_alive()`, `/api/health/ready` in `main.py`.


### Docker DNS (resolve)

   What   Containers find each other by name (`backend`, `frontend`) through Docker's own DNS (127.0.0.11).
          A new container can get a new address, so nginx re-checks the name every 10 s (`resolve`).
   Where  `deploy/nginx/default.conf` (resolver, upstream ... resolve).


### Keep-alive

   What   Reusing one connection for many requests (faster). Both sides close idle ones after a while; the side
          that waits longer can send a request on a connection the other side just closed = a random 502.
          Rule: nginx must give up first (4 s, the apps wait 5 s).


### Graceful shutdown

   What   On restart, stop taking new requests but let running ones finish (we allow 25 s; Docker waits 30 s).
   Where  `--timeout-graceful-shutdown 25` in `backend/Dockerfile`, `stop_grace_period` in production compose.


### TLS certificate check

   What   Encryption alone isn't enough: the client must also check the server's certificate, or anyone in
          the middle can pretend to be the server. Python's `starttls()` without a context does NOT check.
   Where  `ssl.create_default_context()` in `notification_service._smtp_connect`.


### SQLSTATE 23505

   What   Postgres' code for "a unique rule was broken" (e.g. a double click). Only this one becomes 409
          "already done"; other database errors are bugs and must show as 500.
   Where  `_sqlstate()` in `app/core/errors.py`.


### Time-zone-aware date (AwareDatetime)

   What   A date-time that says which time zone it is in ("...Z" or "+05:30"). Without it, "10:00" could mean
          UTC or IST. Task due dates and offer times must carry one.


### Purge job

   What   Deleting a file first marks the row deleted, then removes the stored copy. If storage is down at that
          moment, the `purge_deleted_files` job retries later (`purged_at` shows it's really gone).


### Security review

   What   Someone who didn't write the code reads it looking for ways to break it. Ours (25 Oct) found about 50
          points in code that passed 125 tests. Results: `memory.md` session log, `backlog.md` section 8.


### IPv6 /64 block

   What   Most homes and phones get a whole block of IPv6 addresses (a "/64", billions of them), not one address.
   Why    A limit "per IP address" must count the whole block as one, or a bot just changes address (codeReview CR6).
          Only the limits should group by block; saved records keep the real address.
   Where  Planned: a `rate_key()` helper next to `client_ip()` in `backend/app/core/deps.py`.


### id-token: write (GitHub Actions)

   What   A permission that lets a workflow ask GitHub for a short-lived login token (OIDC).
   Why    Actions use it to log in to outside services. Anything running in that job can request a token,
          so don't mix it with unpinned code (codeReview CR37).


### IPv4-mapped IPv6 address

   What   An IPv4 address written in IPv6 form, like `::ffff:1.2.3.4`. Servers that listen on both kinds
          show IPv4 visitors this way.
   Why    Must be treated as the IPv4 address, or every IPv4 visitor falls into one IPv6 /64 rate limit (codeReview CR6).
### nosniff / sandbox / frame-ancestors (headers for uploaded files)

   What   nosniff: the browser must trust the file type we send, not guess it. `Content-Security-Policy: sandbox`:
          the file opens like a page from nowhere, with no scripts and no access to our site.
          `frame-ancestors 'self'`: only our own pages may show it inside a frame.
   Why    An uploaded file must never run as our website. Chrome won't open a sandboxed PDF, so a real PDF
          (starts with `%PDF-`) gets `frame-ancestors 'self'`; anything else stays sandboxed.
   Where  `backend/app/api/v1/endpoints/files.py` (`view`).
### Rate-limit key / IPv6 /64

   What   The value a rate limit counts by. One home or phone line gets a whole IPv6 "/64" block (billions of
          addresses), so the block counts as one visitor; IPv4 counts per address.
   Where  `core/security.py` `rate_key`, `core/deps.py` `visitor_keys`. Leads and audit rows keep the real address hash.


### Origin check

   What   The browser sends the address of the site a request comes from (`Origin`). The chat WebSocket
          accepts only our own site, because a socket can't carry the `x-requested-with` header.
   Where  `origin_allowed` and `ws_user` in `backend/app/core/deps.py`.


### SSRF (server-side request forgery)

   What   Tricking our server into fetching an address it shouldn't, e.g. an internal one
          (localhost, 169.254.169.254 cloud metadata) and showing the answer.
   Why    Any feature that fetches an address someone types in (the Lead Harvester did, until it was removed
          on 4 Dec 2026).
   Where  None today. The old guard, `safe_get()` in `backend/app/services/harvest_net.py` (https and public
          addresses only), is in git history before the harvester's removal.


### DNS rebinding

   What   A name that points to a public address when checked and an internal one a moment later. Stopped
          by looking the name up once and connecting to that checked address.
   Where  The old `safe_get()` in `harvest_net.py` (git history, see SSRF above).


### Clock skew

   What   Two computers' clocks differ by a few seconds. Comparing a time from our server with a time from
          Google can then give the wrong answer, so we allow a margin.
   Where  `CLOCK_SKEW_SECONDS` (10 s) in `backend/app/core/firebase.py`, used in `deps.py`.


### ID token

   What   A short-lived signed proof of who you are, made by Firebase after you sign in. Our API checks the
          signature with Google's public keys, so nobody can fake one.
   Where  `POST /auth/login` -> `backend/app/core/firebase.py`.


### Email verification

   What   Proof that the inbox is really yours (you click a link sent to it). Needed because anyone can make
          a Firebase account with someone else's email.


### Fresh sign-in (auth_time)

   What   The time you last typed your password. Risky actions, like changing it, need one from the last
          few minutes, so a stolen session alone isn't enough.
   Where  `/auth/password` (5 minutes).


### WebRTC / TURN

   What   WebRTC: how browsers send voice and video to each other. TURN: a relay server needed when they
          can't connect directly. Weeks of work, so calls in chat are skipped (maybe a Jitsi link later).









### COOP / CORP

   What   Two browser security headers. COOP (`Cross-Origin-Opener-Policy`) keeps other sites' windows from
          reaching ours; CORP (`Cross-Origin-Resource-Policy`) stops other sites embedding our files.
   Where  `deploy/nginx/security-headers.conf` (PR #139).


===================================================================================================

## 7. AI and Koko

### LLM

   What   Large language model: an AI that reads and writes text (the brain behind Koko).


### Groq

   What   A company that runs open AI models very fast. Koko uses it now (model `openai/gpt-oss-120b`).
   Where  `backend/app/services/llm.py`, `.env` (`LLM_PROVIDER`, `LLM_MODEL`, `GROQ_API_KEY`).


### Provider switch / LLM_PROVIDER

   What   A setting that picks the AI company (`groq`, `anthropic`, `none`) without changing code.


### System prompt

   What   The hidden instructions given to the AI before the visitor's message (rules + KJS facts).
   Lesson  Rules placed after the long facts block worked better (23 Oct).


### Tokens

   What   Pieces of words. AI companies charge and limit by tokens.


### TPM (tokens per minute)

   What   How many tokens one account may send an AI provider per minute. Groq's free tier allows 8,000
          for gpt-oss. A request bigger than that is refused (413), so Koko must send only what's needed.


### Hallucination

   What   When an AI confidently makes something up. Koko's rules forbid prices, capacities and promises.


### RAG

   What   Retrieval-augmented generation: find the most relevant pieces of our content, then give only
          those to the AI. Planned for when the facts grow too long (needs pgvector).


### pgvector / embeddings

   What   An embedding turns text into numbers so similar meanings are close. pgvector stores them in Postgres.
          Not used yet.



===================================================================================================

## 8. Testing

### pytest

   What   The Python test tool. Each `test_*.py` file holds tests.
   Command  `cd backend && .venv/Scripts/python -m pytest -q`


### Fixture / conftest.py

   What   A fixture prepares something a test needs (a clean database, a logged-in user).
          `conftest.py` holds shared fixtures.
   Where  `backend/tests/conftest.py`.


### pytest-asyncio

   What   Lets pytest run async tests.


### freezegun

   What   Freezes the clock in a test ("pretend it is 09:31 on Monday").


### Test database

   What   A throwaway Postgres in Docker on port 5433. Each test wipes it. Never Neon.
   Rule   Run only one test suite at a time on it.


### Allowed / forbidden test

   What   For every route, one test that the right person can, and one that the wrong person can't.


### Unit test vs end-to-end (e2e) test

   What   Unit test = checks one piece. E2E = runs the real servers and acts like a real user.
   Lesson  E2E found 2 bugs that 121 unit tests missed (24 Oct).
   Where  `scripts/e2e/` (`api_e2e.py`, `browser_e2e.mjs`, README).


### CDP (Chrome DevTools Protocol)

   What   The way a script controls Chrome (open page, click, read text). Our browser e2e uses it directly.


### CI / GitHub Actions

   What   Continuous integration: GitHub runs our tests and build on every push. Red = don't merge.
   Where  `.github/workflows/ci.yml`.


### Lighthouse

   What   Google's tool that scores a page for speed, SEO and accessibility. Goal: 90 or more.


### Vitest

   What   A test runner for JavaScript / TypeScript, like pytest but for the frontend.
   Why    Not used. Our frontend unit tests run on Node's built-in test runner (`frontend/tests`, `npm test`).
          Vitest would be a new dependency, so decide first (codeReview section 4).


### shellcheck

   What   A tool that reads shell scripts and points out common mistakes (missing quotes, unsafe pipes).
   Why    Could check `deploy/*.sh` in CI (codeReview section 4).


### innerText / textContent

   What   Two ways to read the text of a page in JavaScript. `innerText` gives what you can see right now (it
          skips parts hidden at this screen width). `textContent` gives all text, hidden parts and scripts too.
   Why    A "this text is gone" check must use `textContent` (with scripts left out), or it passes just
          because the window is small.
   Where  `scripts/e2e/browser_e2e.mjs` (home page checks).



### OWASP ZAP

   What   A free security scanner. It attacks your site like a hacker would (injections, missing headers)
          and lists findings as High / Medium / Low. Our 26 Nov scan: 0 High, 2 Medium, 5 Low.


### k6

   What   A load-testing tool: it pretends to be many visitors at once (virtual users) and measures speed.
          Ours: fine at 300 users, slow at 600, failing at 1000 before the page cache.


### Mutation check

   What   Break the code on purpose (remove the fix) and run the test: it must fail. Proves the test really
          tests the fix and doesn't pass for the wrong reason.



===================================================================================================

## 9. Production and deployment

### Production / staging / development

   What   Development = our PCs. Staging = a test copy online. Production = the real system KJS uses.


### Server

   What   The computer that runs the app all the time. KJS will give us one (B3).


### nginx

   What   A reverse proxy in front of our app. Handles HTTPS details, upload size, passes the real visitor IP.


### Cloudflare

   What   A service in front of websites: DNS, HTTPS, protection from attacks, caching.


### Cloudflare Tunnel

   What   Connects our server to Cloudflare from the inside, so the server doesn't need open ports.


### Domain / DNS

   What   Domain = the name (kjsindia.com). DNS = the internet's phone book that turns the name into an address.


### HTTPS / TLS

   What   Encrypted web traffic (the padlock). TLS is the encryption underneath.


### SPF / DKIM

   What   DNS records that prove our emails really come from us, so they don't land in spam.


### Backup / pg_dump / restore drill

   What   pg_dump saves the whole database to a file. Restore drill = actually restoring it on a fresh machine
          to prove the backup works. "A backup you haven't restored isn't a backup."


### WhatsApp Cloud API

   What   Meta's official way to send WhatsApp messages from software. Needs business verification (B4).
          The WhatsApp button on the website is just a link (`wa.me`), which needs no approval.


### Sentry / UptimeRobot

   What   Sentry = collects errors from the live app. UptimeRobot = alerts us if the site goes down.
          Optional, decide in production.


### Rollback

   What   Going back to the previous working version when a new one breaks.
   Where  `deploy/README.md` section 4. A rollback of code does not undo a migration: restore the backup.


### deploy/ folder

   What   Everything needed to run the platform on the production VPS.
   Where  `deploy/docker-compose.prod.yml`, `deploy/nginx/default.conf`, `deploy.sh`, `backup.sh`,
          `restore.sh`, `.env.production.example`, and the guide `deploy/README.md`.


### deploy.sh

   What   One command to update the server: pull code, build images, back up, migrate, restart, health check.


### backup.sh / restore.sh

   What   backup.sh saves the database (pg_dump) and uploaded files, reads the whole dump to check it, keeps
          14 days. restore.sh puts a backup back (asks you to type RESTORE first).
          `test-restore.sh` tests both on a throwaway copy. Never run it on the server.


### Rollback (transaction)

   What   Cancelling a transaction, so the database is exactly as it was before it started.
   Why    `restore.sh` deletes and reloads the database in one transaction. If that step fails, the delete
          is cancelled too, so the old data stays. The later steps (files, migrations, rights) are not in
          the transaction: if one of them fails, the old data is already gone, and the printed undo
          command puts it back from the safety backup.


### pg_dump / pg_restore

   What   Postgres's own tools to save a whole database to one file, and to load it back.
          `-Fc` = custom format: compressed. `pg_restore -l` only lists the contents, so it passes a cut-off
          file. `pg_restore -f /dev/null` reads the whole file and saves nothing: that is the real check.


### cron / crontab

   What   Linux's timer. A line in `crontab -e` like `30 2 * * * /path/backup.sh` runs it every night at 02:30.


### Dockerfile

   What   The recipe for building a Docker image: start from a base image, copy files, install packages, set the start command.
   Where  `backend/Dockerfile`, `frontend/Dockerfile`.


### Multi-stage build

   What   A Dockerfile with several steps (stages). Early stages install and build; the last stage copies only
          the result. The final image is small and has no build tools in it.
   Where  `frontend/Dockerfile` (deps → build → run).


### .dockerignore

   What   Files Docker must not copy into an image (`.venv`, `node_modules`, `.env`, tests).


### Next.js standalone output

   What   A build mode that creates `server.js` plus only the packages the server needs.
   Why    The website image is 255 MB instead of carrying all of `node_modules`.
   Where  `next.config.mjs` (`NEXT_STANDALONE=1`, set only inside Docker).


### Non-root user (in a container)

   What   The app runs as a normal user (`kjs`, `node`), not as root.
   Why    If someone breaks into the app, they get a user that can't change the system.


### HEALTHCHECK

   What   A command Docker runs every 30 seconds to ask "is the app still answering?". If not, the container is
          marked unhealthy.


### Compose profile

   What   A tag that keeps a service off unless asked for. `cloudflared` has profile `tunnel`, the test database
          has profile `test`.


### Log rotation

   What   Old log files are cut and deleted automatically (ours: 5 files of 10 MB), so logs never fill the disk.
   Where  `x-logging` in `deploy/docker-compose.prod.yml`.


### Image tag

   What   A label on a Docker image version. `deploy.sh` tags each build with the git commit (`kjs-api:ebfe12a`),
          so you can roll back to any of the last 3.


### Security headers

   What   Extra response headers that tell the browser to be careful: `X-Content-Type-Options: nosniff`,
          `X-Frame-Options` (no framing by other sites), `Referrer-Policy`, `Permissions-Policy`.
   Where  `deploy/nginx/default.conf`.


### gzip

   What   Compresses text responses before sending. The home page goes from about 50 KB to 10 KB.


### WebP

   What   An image format, usually much smaller than JPG at the same quality. `next/image` already sends
          our fixed images as WebP. Planned for uploaded photos too (backlog R43).


### Cloudflare Cache Rule

   What   A Cloudflare setting that says which addresses it may keep copies of. By default Cloudflare only
          caches addresses ending in a file type (.jpg, .css...), so `/api/v1/public/files/12` needs a rule.
   Where  Cloudflare dashboard (backlog R44).


### Cache-Control: immutable

   What   Tells browsers "this file never changes, keep it for a year". Safe for Next.js build files because
          their names change whenever their content changes.


### client_max_body_size / 413

   What   nginx's largest allowed request. Bigger uploads get status 413 "too large". Ours: 26 MB.


### HSTS

   What   A header that tells browsers "only ever use HTTPS for this site". Turned on in Cloudflare.


### Production safety checks

   What   On start-up in production, the API checks its settings. Default secret, `http://` address, localhost
          origins, example database password or missing R2 keys: it refuses to start and says which.
   Where  `production_problems()` in `backend/app/core/config/__init__.py`, tests in `test_production_checks.py`.


### Smart App Control

   What   A Windows 11 feature that blocks programs it doesn't trust. Error: "An Application Control policy has
          blocked this file". It blocked `backend\.venv\Scripts\python.exe` on 25 Oct (backlog B12).
          Turned off on this PC on 26 Oct. Off = no more blocks, but one less safety layer; Defender antivirus
          still scans files. Once off, it can only come back with a Windows reset.


### MSYS_NO_PATHCONV

   What   Git Bash on Windows rewrites `/srv/...` paths into Windows paths. Setting `MSYS_NO_PATHCONV=1` stops it.
          Only matters when testing Linux scripts on Windows.


### dash

   What   A small, fast shell. On Debian images like our backend's `python:3.12-slim`, `sh` is dash, not bash,
          so some bash features may not work there.


### Mount point (Docker volume)

   What   The folder inside a container where a Docker volume is attached. It can't be renamed or replaced
          while it is attached, only the things inside it can.
   Where  `/srv/kjs_files` in the backend container (codeReview CR1).


### Pipe exit code (pipefail)

   What   In `a | b`, the shell normally reports only whether `b` worked. If `a` fails, nobody notices.
          `set -o pipefail` makes the whole pipe fail when any part fails. It works in bash and in the
          `postgres:17-alpine` db container. Don't rely on it in the backend container's `sh` (dash, see
          above): use `bash -c` there instead of `sh -c`.
   Why    `restore.sh` pipes `pg_restore` into `psql`; a bad backup file could empty the database (codeReview CR1).
          pipefail alone doesn't prevent that: it only changes the exit code at the end, after `psql`
          has already run the DROP and committed. The fix checks the backup before deleting anything, and
          if `pg_restore` still fails, sends `psql` a statement that errors, so the transaction is cancelled.


### pg_isready

   What   Postgres's "are you ready?" command. Without `-h` it checks the local socket; with `-h 127.0.0.1`
          it checks the network port the app really uses.
   Why    The database health check uses it, and on the very first start the socket answers too early (codeReview CR34).
   Where  `deploy/docker-compose.prod.yml`.


### trap (shell)

   What   `trap 'command' EXIT` runs the command when the script ends, whether it worked or failed.
   Why    For cleanup that must always happen, like deleting temp files or starting the app again.
   Where  `deploy/restore.sh` already uses one to start the app again.


### Dependabot

   What   A GitHub bot that opens PRs to update old or unsafe dependencies.
   Why    Its PRs get no secrets, so workflows that need a secret fail on them (codeReview CR37).


### exec (shell)

   What   `exec command` replaces the running script with `command`; nothing after that line runs.
   Why    A way for `deploy.sh` to restart itself as the newly pulled version (codeReview CR35).
### Public bucket / r2.dev / asset base address

   What   A public bucket is an R2 bucket anyone can read by its link (our website pictures, `kjs-site-assets`).
          r2.dev is Cloudflare's free test address for it (slowed down; not for real traffic). The asset base
          address is the bucket's address the site puts in front of `/images/...` and `/flags/...`.
   Where  `NEXT_PUBLIC_ASSET_BASE` (frontend build) = `ASSET_BASE_URL` (`deploy/.env`); `shared/lib/assets.ts`.


### remotePatterns (Next.js images)

   What   The list of outside addresses Next.js may load and resize pictures from.
   Where  `frontend/next.config.mjs`; the R2 bucket is added there when the asset base is set.
### Off-site backup

   What   A copy of the backups somewhere else than the server, so a dead disk or a wrong delete loses nothing.
          Ours: R2 bucket `kjs-bkp-prod`, its own key, encrypted with `openssl`, kept 30 days.
   Where  `backend/app/backup_r2.py`, `deploy/backup.sh` step 4, `deploy/README.md` 5.4.


### Health check (/healthz)

   What   An address a deploy or Docker asks "are you really working?". Ours answers 200 only when Next.js
          reaches the API and the database right now.
   Where  `frontend/src/app/[locale]/healthz/route.ts`, `deploy/deploy.sh`, `frontend/Dockerfile`.


### VPS (virtual private server) / node

   What   A slice of a big physical machine in a provider's data centre, rented by the month or hour. You get
          root access like your own server; the provider handles power, hardware and the network. E2E calls
          it a "node". Options compared: `backlog.md` R59, R69.


### vCPU (shared / dedicated)

   What   A share of a real processor. Usually 2 vCPUs = 1 physical core (hyper-threading). Shared: other
          customers use the same cores, so speed can dip (cheaper). Dedicated: the cores are only yours.
          Not a GPU (a graphics chip for AI and video; we don't need one).


### RAM / swap

   What   RAM = the server's working memory. When it runs out, Linux kills a program (often Postgres).
          Swap = disk space used as spare RAM: slow, but stops a short peak from crashing the site.
          Our guess: about 2–3 GB on a normal day, 4–5 GB while building the website.


### Snapshot / saved image

   What   A copy of the whole server disk at one moment. Take one before a risky change. On E2E a snapshot
          becomes a saved image to start a NEW node from (no in-place rollback). Not a replacement for our
          own database backups.


### IOPS

   What   Disk reads / writes per second. Higher = a faster database on busy days.


### Security group

   What   The provider's firewall around a server: which ports and addresses may come in or go out. With a
          Cloudflare Tunnel, no web port needs to be open.


### Region / data centre

   What   Where the server physically is. Closer to the users = faster pages (E2E: Delhi or Chennai).


### Egress (outgoing data)

   What   Data the server sends out (pages, files, videos). Some providers charge per GB. E2E VMs: free.
          R2: free.









### Page cache (nginx proxy_cache)

   What   nginx keeps a copy of a public page for a few seconds (ours: 10 s) and serves it to everyone,
          so Next.js renders it once instead of for every visitor. The portal and API are never cached.
   Where  `deploy/nginx/` (PR #140). `deploy.sh` empties it on each deploy.


### Dead man's switch (backup ping)

   What   A check that alerts when an expected "I'm alive" ping does NOT arrive. `backup.sh` pings
          healthchecks.io after each backup; a missed night alerts too (PR #115).


### CodeRabbit

   What   An automatic reviewer that comments on every GitHub PR. "CodeRabbit = pass" in CI only means it
          ran, not that it found nothing.
   Read   `gh api repos/Kjs-v/kjs-global-site/pulls/N/comments` (line comments) and `.../issues/N/comments`.
   Watch  It finds different things than our own review (accessibility, nginx defaults). Read both on every PR.


### Email enumeration protection (Firebase)

   What   Firebase answers "sent" for every reset or verify request, even for an email with no account, so
          nobody can probe which emails exist.
   Watch  "Email sent" on our page doesn't mean a mail went out: only an email listed in Firebase >
          Authentication > Users gets one.


### Authorized domains (Firebase)

   What   The websites Firebase trusts for sign-in and for the links in its emails. A site not on the list
          gets "unauthorized domain". Where: Firebase > Authentication > Settings.
   Watch  Add the new domain here whenever the site address changes.


### MX record / nameservers

   What   MX records say which server receives a domain's email (kjsindia.com: Google Workspace).
          Nameservers say which company runs the domain's DNS (kjsindia.com: Hostinger).
   Watch  Pointing MX at another provider moves ALL incoming email there. An R2 custom domain
          (cdn.kjsindia.com) needs the DNS on Cloudflare.


### App password (Google)

   What   A 16-letter password Google makes for one app (e.g. an SMTP sender), so the real password is never
          used. Needs 2-Step Verification on the mailbox. A secret: only in `.env` or the Firebase console.


===================================================================================================

## 10. Ideas and habits

### Idempotent

   What   Doing something twice has the same effect as doing it once. Our alerts are: a unique index stops a
          second copy.


### Pure function

   What   Same input gives the same output, with no database or clock inside. Easy to test.
   Where  Board step maths in `board_service.py`.


### Retries with backoff

   What   If sending fails, wait a bit and try again, waiting longer each time.


### Thin router, fat service

   What   Routes only pass data along. All rules live in services, so they are tested once and reused.


### Assumption logging

   What   When something is unclear, build the most sensible version and write the guess in
          `backlog.md` section 3 so it can be checked.


### Keep context in files

   What   Decisions go to `memory.md`, open items to `backlog.md`, today's work to `checklist.md`.
          A new session starts by reading them.
### Stacked pull requests

   What   PRs built on top of each other (#35 → #36 → … → #39), each with its own small diff. Merge them in
          order. A fix on an early one is merged down into the later branches.
   Watch  GitHub's "conflicting" flag can be out of date: merge `main` into the first branch locally to check.
   Watch  Before merging the next PR, change its base to `main` (Edit next to the title). Merged into its old
          base, it never reaches `main` (19 Nov: #104, fixed by #107; again 4 Dec: #198, fixed by a new PR).
   Watch  Change the later PRs' base to `main` BEFORE merging the first one, and don't delete its branch on
          merge: deleting it made GitHub close #116 and #118 (27 Nov, re-raised as #139, #140).






### Breakpoint

   What   A marker on a line that pauses the program there, so you can look at the values and step forward.
   Where  VS Code: click left of a line number, then press F5. See `debugging.md`.


===================================================================================================

## 11. How we learn

1. Never commit code you can't explain. Ask until you can.

2. Learn just in time: the topic you need this week, not a whole course first.

3. Predict, then run. Say what you expect before running a test. Being wrong is where learning happens.

4. Type the first one yourself (first endpoint, first migration), then let the AI draft and you review.

5. Teach it back: explain what you built to your teammate in 2 minutes.

6. Write 2 or 3 lines a day in `learning/learning-log.md`, in your own words.


Red flags in AI-written code:

   a.  New packages you didn't ask for.
   b.  Tests that only check the happy path.
   c.  Catching every error and ignoring it.
   d.  Secrets, addresses or ids typed straight into the code.
   e.  Business logic in the router instead of the service.
   f.  A missing permission check or audit row.
   g.  Many unrelated files changed at once.


Good questions to ask the AI:

   a.  "Explain ___ in 5 lines with a tiny example."
   b.  "What problem does ___ solve? What did people do before it?"
   c.  "Show where we use ___ in our repo."
   d.  "What are 3 mistakes beginners make with ___?"
   e.  "Quiz me with 3 questions on what we just built."
