# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## One Leads page, PR A: one buyer = one person (13 Dec, PR #77)

Decided by Vineet (13 Dec):
- One Leads page; Website / Koko / Internal are a filter. The All Enquiries tab goes. Lead response timers go: tickets handle deadlines.
- Same buyer = same phone (6+ digits) OR same email, also through a third enquiry (the old Contacts rule). One row per buyer.
- Giving a buyer gives all their open enquiries to one person (one ticket). A closed enquiry stays as history.
- A buyer already with someone: their new enquiries go straight to that person (also typed-in and imported ones).
- Imported records that match an enquiry are not listed again.
- Merging is left to Vineet.

What PR A does (backend):
- Migration 0058 `leads.person_id` (smallest lead id of the buyer), filled for old leads.
- `lead_person_service`: link (advisory lock per phone/email key), holder_of, join_holder, add_to_ticket, split_people.
- Leads list per buyer + `source` filter; give by `person:<id>`; Move moves the whole buyer; take-back per buyer, never
  while one enquiry is answered; the take-back job also joins buyers split between a colleague and the free list.

Choices made without asking (can be changed):
- A holder on leave is still the holder. A switched-off holder is no holder (the enquiry stays unassigned).
- Two holders (old data): the one with the newest open enquiry counts.
- An owner's handover moves only the enquiries they hold; an admin's Move moves all open ones.

## One Leads page, PR B: staff read the list (13 Dec, PR #78, stacked on #77)
- The list and countries need leads.view. leads.assign or leads.view_all see every buyer + records; staff see their
  own + unassigned buyers, no records. Give, people and Excel stay leads.assign (+ leads.download).
- Order changed from the first plan: staff access ships before the page, or staff would lose every lead list.
- Review fixes on #77 (two rounds), kept for the record: a buyer is never lost or split (two rows of one buyer in a
  file, a typed-in lead whose holder changed, reopen / take refused while the buyer is with someone else, a hand-over
  of a free enquiry never splits); take-back only takes leads that were on its clock; the job never waits on a
  locked account or lead (no deadlock); index on coalesce(person_id, id); the Excel keeps every record; the
  typed-in lead's creator may add its files for creator_file_minutes (leads.ini, default 30); placeholder numbers
  (0000000000, 1234567890) are nobody's. Later (backlog): phone-match speed with stored digits; tell an admin when
  a new enquiry ties two held buyers together.

## One Leads page, PR C: the page and the look (13 Dec, stacked on #78)
- `/employee/leads` (features/leadsHub/LeadsPage): source chips (with new-lead counts), one filter bar (search,
  state, More filters, removable chips), filters in the address, per-buyer table (cards on a phone), a bar when rows
  are ticked, Give / Add lead / Import in a drawer (shared/ui/Drawer). Staff: no ticks, Give, Download, records.
- The menu's Leads link opens it; no lead tabs. Old pages (/employee/contacts, koko-leads, internal-leads,
  /admin/leads, /admin/leads-hub) redirect there. The two old admin rules are now leads.view (they only redirect).
- Lead page: Ticket card (contact detail returns `tickets`), Tickets tab (was Task), no timer pill, no Proposals,
  "Move to…" (was Lead Share), back to Leads.
- Left for PR D: LeadSourceList and the contacts list endpoint are unused; bell links to /admin/leads redirect.
