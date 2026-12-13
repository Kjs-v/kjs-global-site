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
