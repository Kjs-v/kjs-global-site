# Session notes (Kunal)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Monitoring upgrade: meetings, break limit, daily idle lock, install links (15-16 Dec)

Plan: the "Monitoring upgrade plan" doc. PRs: KJS #164 (`feat/monitoring-meetings`), KJS #165
(`fix/duplicate-migration-0066`), monitoring Kjs-v/kjs-monitoring-ext#15 (`feat/meetings-idle-daily-hardening`).
Merge order: monitoring #15 and its deploy first, then KJS #165, then KJS #164.

### What was built
- **1. Productive rules** (monitoring `backend/config/monitoring.yaml`): 79 rules. `kjsindia.com` covers the CRM and
  every KJS site. `explorer.exe` left out on purpose (it is "in front" on an empty desktop).
- **2. Install links** (both sides): `valid_hours` any number of hours up to 10 years, or null = never expires.
  KJS `GET /monitoring/laptop-links`, `POST /monitoring/laptop-links/{id}/cancel` (admins); monitoring
  `GET /api/crm/enroll-tokens`, `POST /api/crm/enroll-tokens/{id}/cancel`. Laptops page: "Link works for" and
  "Install links not used yet".
- **3. Daily idle lock** (monitoring + agent): `lock.idle_daily_limit_min = 75`, `idle_daily_step_min = 15`, checked
  after each activity upload (`lock_engine.check_daily_idle`). `lock_events.kind` = closed / idle / idle_daily.
- **4. Break limit** (`config/breaks.ini`): `daily_limit_minutes = 60`, `limit_grace_minutes = 5`; a new break is
  refused once the hour is used (`break_limit_reached`); job `break_limit` ends a break at 65 minutes.
- **5. Meetings**: sent to monitoring as `break_start` with `break_type = "meeting"` (`attendance_events.break_type`).
  Monitoring state MEETING: not tracked, never locked (even with `idle_lock_always`), counted as worked and
  productive (`daily_summaries.meeting_min`). A lock approved as meeting / client_visit counts as meeting time.
  - KJS: `models/meetings.py`, migration `0071_meetings.py`; `services/meeting_service.py` (start, end with MoM,
    write_mom, decide, check-in/out and regularization hooks) plus `services/meetings/jobs.py` and `lists.py`;
    `config/meetings.ini`, module `meetings` (needs attendance); endpoints under `/attendance/meeting*`;
    `features/meetings` (Meeting button, Meetings page `/employee/meetings`).
  - Jobs: `meeting_approval` (past 120 min the manager or admins are asked; rejected = ends at the mark),
    `meeting_mom_reminders` (24 h), `meetings_from_unlocks` (approved unlocks of the last 7 days, asked with
    `since`; job hours only).
  - Meeting minutes leave out break time inside a meeting (`services/break_time.py`: `intervals`, `outside`;
    `break_service.minutes` lives there now because break_service was at the 400-line limit).
  - Agent 0.3.0: tray "In a meeting" (blue), no idle lock in a meeting.

### Fixes along the way
- Code review (monitoring): `idle_daily_message` checked on save; a failed lock push no longer fails the upload;
  extension batches sized in UTF-8 bytes (extension 0.3.1); agent skips spans the extension re-sends (`SentSpans`).
- Installer (monitoring `agent-windows/install/install.ps1`): an upgrade no longer moves the data folder aside when
  the old installer left it owned by the admin who ran it (domain / Entra admins lost the device token). Each file is
  checked instead: what a normal user made is moved aside, the agent's own files stay.
- CI on #164: meeting_service split (file size); tests switch `meetings` off with attendance; API tests send `HDR`;
  4 new jobs in `EXPECTED_JOBS`; `clean_test_data` empties `meetings`; break reminder test without the limit.
- main had two migrations with id 0066 (screen_settings, and ticket_comment_reads from #146): CI stopped at
  "Multiple head revisions". #165 renumbers ticket_comment_reads to 0070 (and skips creating the table if a database
  already has it); meetings is 0071 on top.

### After merging
- Monitoring: `alembic upgrade head` (d4e8a1f6b2c9, e5f9b2c7d1a3, f6a1c3e8b2d4, a7b3d9e1c5f2).
- KJS: `alembic upgrade head` (0070 ticket comment reads, 0071 meetings).
- Laptops: `MonitorAgent-0.3.0.zip` (monitoring `agent-windows/dist`, with a new-PC guide and an upgrade guide).
  Try one upgrade on a PC with 0.2.0 first. Upload extension 0.3.1 to the Chrome Web Store.

### Tests
- Monitoring: backend 317+ pass, agent 147, extension 40, dashboard 21 (no CI in that repo; run locally).
- KJS: CI 2218 backend tests passed on #164 before the last two changes; the latest run is in CI.
- KJS frontend: CSV Windows-1252 test fails locally only (not touched by this work); CI frontend passes.

New terms for kb.md: daily idle limit, install link, meeting (laptop state), MoM.

## Profile photo instead of initials: top bar, sidebar, chat (22 Dec)

Branch `feat/profile-photo-avatars` (not committed yet). A person's photo = their newest picture in their profile
files (owner "user"), the same one UserCard and the chat profile panel already showed.

### What changed
- Backend: `services/auth/profile.py` has `photo_id(db, user_id)` and `photo_ids(db)` (one grouped query, active
  people only). `chat_people.py` now uses `photo_id` from there (its own copy removed).
- `GET /auth/me` sends `photo_file_id` (`MeOut`). New `GET /chat/photos` -> `{photos: {user id: file id}}`, any
  logged-in staff member (photos were already readable by everyone, `auth/profile.py _photo_access`).
- Frontend: `shells/portal/AccountMenu.tsx` `Avatar` takes `photoId` (top-right button, its menu, the sidebar card
  in `PortalShell.tsx`). `features/chat/photos.ts` asks `/chat/photos` once per page load; `features/chat/Avatar.tsx`
  shows the photo. Both fall back to initials if there is no photo or it fails to load.
- Tests: `backend/tests/test_chat_people.py`: photos need login (401), only the newest photo of active people,
  `/auth/me` carries my photo.

### Not checked yet / for later
- Backend tests not run on this laptop (no `backend/.venv`, no Docker test DB): run them or let CI.
- A new photo shows in the top bar after the next `/auth/me` (next page change), and in chat after a reload.
- Other round icons still show initials only: Employees pages (`features/people/parts.tsx`), boards (`BoardDetail.tsx`).
- `npm test` on this laptop: 1 old failure (CSV Windows-encoded test), same on `main`.

## Lead agent in the portal: records, Lead finder pages, design look (22-23 Dec)

Branch `feat/lead-agent-records` (on `main` 1de22f33). Backlog R146 + R147.
Plan: the "Lead platform integration into kjs-global-site" doc (option A) and the design board "Lead agent in the
portal: page designs". The lead platform itself is the separate `lead/` project (its version 0.6 goes with this).

### What was built
- **1. Lead agent records (R146)**: "Send to portal" on the lead platform makes a buyer record that auto-assign gives
  out like an imported one.
  - Migration `0079_buyer_record_source.py` (after 0078): `buyer_records.source` ("import" / "lead_agent", indexed)
    and `external_key` (String(60), unique, "la:<id>"). Applied to Neon 22 Dec.
  - `record_import.save_rows`: the Excel / CSV import's save step, shared, so both use the same duplicate rules.
  - `POST /api/v1/integrations/lead-agent/records`: no login, signed with `LEAD_AGENT_SECRET` (HMAC-SHA256 of
    timestamp, method, path, body hash; 5-minute window). One answer per lead: added / duplicate / refused + reason.
    An external_key over 60 characters is refused, never cut; the 1 MB cap is checked while the body is read.
  - `config/lead_agent.ini`, module `lead_agent` (default off; modules.ini = admin), permission `records.lead_agent`,
    `GET /api/v1/lead-agent/status`. Leads page: "Lead agent" source chip, tag and status line.
  - `deploy/docker-compose.leads.yml` + `deploy.sh`: backend joins the `kjs_leads` network when it exists.
- **2. Lead harvesting from the portal (R147)**: the whole lead agent worked from the portal, read and write. The lead
  platform keeps its own database and agent; its own website stays for admins as a fallback.
  - Gateway `/api/v1/lead-harvest/api/...` -> the lead platform's `/api/leads/...` as the person, signed
    ("portal-user" HMAC naming kjs:<user id> and the role) in `services/lead_harvest_service.py`. Reading needs
    `harvest.view`, any change `harvest.work`; `harvest.manage` = "manager" there (tasks, block list, review, fair
    contacts, all leads). Audit row per accepted change; only /api/leads paths; 3 MB body cap.
    `/api/v1/lead-harvest/people` names the people. Errors in the portal shape; lead platform down = 503.
  - `.env`: `LEAD_PLATFORM_URL` (new). lead_agent.ini: `call_timeout_seconds`, `export_timeout_seconds`.
    modules.ini: `lead_harvest = admin`.
  - Migration `0080_lead_harvest_permissions.py`: harvest.* and records.lead_agent to everyone with assign.manage
    (roles, role copies, extras); listed in test_roles.py. Applied to Neon 23 Dec: Admin, Super admin and Manager,
    11 people.
  - Lead platform side: `lead/backend/app/leads/auth.py` accepts the signed calls; its admin token still works.
- **3. Lead finder pages in the design's look (23 Dec, later)**: "go with the ui which we have finalize in the artifact".
  - Menu group **Lead finder** (RENAMED_GROUPS keeps a saved "Lead harvesting" place), one link and one page per
    screen: `/admin/lead-harvest/<view>` (`[view]/page.tsx`) for Active demand, Prospects, Needs contact, Review queue,
    Search tasks, Fair contacts (harvest.manage only), Block list, Reports, Agent. `/admin/lead-harvest` redirects to
    Active demand. nav.ts `HARVEST_VIEWS` gives one PAGES rule each; `tests/permissions.test.mjs` BEFORE lists them.
  - `features/leadHarvest`: screens brought over from the lead platform, restyled. A lead opens on the same page as
    `?lead=<id>` (full page): header card (WhatsApp / Call / Email / Send to portal), sales pipeline (click a stage),
    tabs Info, Contacts, Why this lead, Notes, Call log, Follow-ups, Timeline; Products, Quick actions, Engagement
    summary on the right. Review queue as cards; Search tasks as cards with the run log; New task is the simple
    4-question form ("Find new buyers") with a summary, the rest under More options; new Agent screen from the
    agent's heartbeat. `leads.css` uses the portal tokens (`--portal-*`), so dark mode follows the portal.
- **4. Menu cut to four links (23 Dec, later)**: "i only need prospects search task report and agent". Lead finder now
  has Prospects, Search tasks, Reports, Agent (nav.ts `HARVEST_VIEWS`, 4 PAGES rules, BEFORE map updated). The rest are
  tabs inside (`?tab=`, views.ts `LISTS` / `TASK_TABS`): Prospects = Active demand, Prospects, Needs contact, Review
  queue (with counts; opens on Prospects); Search tasks = Search tasks, Block list, Fair contacts (managers only).
  `/admin/lead-harvest` now opens Prospects. An open lead keeps its tab, so Back returns to the same list.
- **5. One page, and the four lists explained (23 Dec, later)**: one menu link "Lead finder" with the portal's own
  PageTabs on top (nav.ts `HARVEST_TABS`: Prospects · Search tasks · Reports · Agent, like Employees). A lead is in
  exactly one list (lead platform: in review first, else buy request/tender -> Active demand, else contact ->
  Prospects, else Needs contact; list queries leave out leads in review). The confusion came from the score reasons
  ("+10 prospect", "review: ...") on the lead page: now worded "+10 fits as a buyer (no buy request yet)" and "why it
  is in review: ...". Prospects page: yellow guide card "What the four lists mean" (views.ts `LIST_MEANING`); lead page
  header: the list it is in, what that means, and for review the reason and where it goes when approved.

### Tests and checks (this laptop: Python 3.12, portable Postgres 16 on port 5440 instead of Docker)
- `test_lead_agent.py` 14/14, `test_lead_harvest.py` 19/19, test_modules, test_roles, permission tests pass. Lead
  platform `test_v06_portal_users.py` 14/14 (backend 65 pass).
- Full backend suite reached 43% (1000 passed) before the laptop ran out of memory: let CI run the rest. Two attendance
  tests (test_shift_creation_and_assignment, test_excel_export_endpoint) fail in the full run and pass alone: flaky.
- ruff check + format pass. Frontend: tsc 0, eslint 0 errors (4 warnings in the brought-over code), npm test 347/348
  (the old CSV Windows-encoded test, same on main). Lead finder pages compile on the dev server (200).
- Checked against the real lead platform with read-only calls (manager list, tasks, agent, view-only POST refused 403).

### Not checked yet / for later
- Lead finder screens not seen logged in yet (only compiled); no lead has been sent to Neon yet (Send creates real
  buyer records).
- Not shown because the lead platform has no data for them: per-model AI answers today, "Write first message", menu counts.
- After merging: `alembic upgrade head` (Neon already at 0080); copy lead_agent.ini and the modules.ini lines; set
  `LEAD_AGENT_SECRET` and `LEAD_PLATFORM_URL` in .env; `docker network create kjs_leads`.
- Guesses: modules.ini lead_agent / lead_harvest = admin to start; category map in lead_agent.ini; who gets harvest.*
  first (assign.manage holders); a view-only person sees leads like "sales"; delete is a harvest.work action.
- New terms for kb.md: agent lead, external_key ("la:<id>"), HMAC signature, gateway.

### Review of PR #208 (23 Dec): fixed
- The lead CSV export needs `leads.download` and writes an audit row (`lead_harvest.exported`, with the filters).
- `records.lead_agent` is checked for the "Lead agent" filter, tag and chip, and in the Excel.
- Search task form (`taskAnswers.ts`): a saved task keeps its sources and buyer types unless "who" changes; typed product
  words never drop a picked product. Follow-up (`followUp.ts`): only "Clear it" removes one. A fresh page per lead.
- A NUL in a lead no longer fails the call; in `external_key` that lead is refused. Fair CSVs are read with `decodeCsv`.
- Shared code used: `api()`, `Tabs`, `countryByCode`, and `saveFile`, now in `shared/lib/` (also Leads and Monitoring).
- Later: the Auto-assign page still shows the agent's list names to assign.manage holders without records.lead_agent.
