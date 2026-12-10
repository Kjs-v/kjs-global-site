# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Remove the Lead Harvester (4 Dec, branch `chore/remove-lead-harvester`)

Vineet: "remove the lead harvester completely, including UI": it is being built as a separate system; later this
one will only receive its data through an API.
1. Removed: the Client Schedulers page and menu item, the harvest API, model, schemas, services (harvest_service,
   harvest_filter, harvest_net) and its background job, `HarvestIni`, `config/harvest.ini`, the `lead_harvester`
   area (backend and frontend), `HARVEST_*` in `.env.example`, and the 5 harvest test files.
2. Migration 0045 drops `harvest_runs` and `harvest_sources` (decided: no backup, the data goes). Downgrade puts
   them back empty. Buyer records the harvester added ("Harvester - <date>" lists) are not touched.
3. Edge cases checked (script, no DB): a leftover `lead_harvester` line in modules.ini only skips that line (chat,
   batches, order boards stay off, even on a first start); a leftover harvest.ini, `KJS__HARVEST__*` or
   `KJS__MODULES__LEAD_HARVESTER` is ignored with a start-up warning; old links to /admin/client-schedulers have
   no area (page not found). New test `test_lead_harvester_is_gone`.
4. For later (the API for the new system): its duplicate check (leads + buyer records by email / phone) and
   DPDP filter are in the old `harvest_filter.py`, and the SSRF guard in `harvest_net.py` (git history).
5. Docs: README, uiRestructUpdate.md, kb.md (SSRF, DNS rebinding, savepoint). track / memory / backlog (R75) left
   for the merge.
6. Ran: 1279 backend tests, 148 frontend tests, tsc (0 source errors; stale .next* folders list the old page
   until the next build), migration down and up on the test DB.

## Chat on for everyone (4 Dec, branch `feat/chat-on-for-all`, stacked on `chore/remove-lead-harvester`)

Vineet: "in the next PR turn on chats for all".
1. `config/modules.ini`: `chat = off` -> `chat = on` (everyone). Chat needs no other area. Applies about a minute
   after deploy, no restart.
2. Stacked on #197 because main still has the `lead_harvester` line right under `chat`: built on main, the two
   PRs conflicted in modules.ini (checked with a trial merge).
3. Ran: test_modules, test_config_features, chat tests (82 passed).

## Staff portal new look + Phase 4 (10 Dec, PRs #24 to #34, stacked in that order)

Plan: mine.md "Plan: staff portal new look". Vineet: "finish all, run code reviews", plus edge and must-fail tests.
1. Switch: `config/portal.ini` `new_look` (default false), sent in /auth/me. Off = website and portal exactly as
   before (old colour names read CSS variables whose fallbacks are the old values; new styles are `newlook:` or
   `:where(body:has(.portal-new))` rules in globals.css's components layer). Page edits (#26-#28) are not behind it.
2. PRs: #24 colours + kit, #25 sidebar/top bar, #26 Dashboard/Today/Leads/Reports, #27 People/Holidays/Approvals,
   #28 Settings/Alerts/Activity log in plain words + tab titles, #29 old buttons follow the look, #30 edge-case
   tests, #31 "14 enquiries vs 5 leads" (enquiries vs people: wording + leads_people, not a counting bug),
   #32 leads summary + timer rings (server sends timer_used in working minutes), #33 Needs you + Recent activity
   (leads_overdue in /admin/stats), #34 Ctrl K quick find.
3. Each PR had an independent review; crucial and most minor findings fixed and pushed (see each PR's last commit).
4. Not done: by-eye check with new_look = true (desktop + phone, long names, 0/500 rows, Hindi); Attendance,
   Monitoring, Chat, Team pages not restyled (risk 11, attendance work). Merge order #24 -> #34, Vineet merges.
5. Ran: frontend tsc + npm test (210 pass) on every PR; backend tests only in CI (no Docker locally); the pure
   SLA timer maths checked locally without a DB.
6. Repo was made public by Vineet for CI minutes (temporary). Make it private again; secret scan found only test
   values and the public Firebase web key (restrict it to kjsindia.com in Google Cloud).
