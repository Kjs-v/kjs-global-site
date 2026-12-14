"""The leads page (plan E): website enquiries and imported records in ONE list, with filters; give many at once to
one or more people (one ticket each); download as Excel.

Rules (decided by Vineet, 11-12 Dec 2026):
- Everyone with `leads.view` reads the list (13 Dec): `leads.assign` or `leads.view_all` see every buyer and the
  imported records; others see only buyers whose visible enquiries are theirs or unassigned, and no records.
  Giving and the people list need `leads.assign` (protected); the Excel also `leads.download` (protected). No PIN yet.
- Only UNUSED rows are given: an enquiry still unassigned, open and with no outcome; a record the auto-assign could
  give (_giveable). Rows already with someone are skipped and counted, never moved.
- Split: a number per person, or evenly turn by turn when none is typed.
- Each person's share is one ticket (source "assignment"), closed by itself when nothing in it is still open with them.
- An enquiry given here and still "new" after assign.ini take_back_days working days goes back to unassigned (the
  person gets a bell the working day before), like imported records.
- One buyer = one row (decided 13 Dec): enquiries with the same phone or email are one person (leads.person_id).
  Giving that row gives all their free open enquiries to one colleague. A buyer with an open enquiry held by
  someone is "with someone" and never given again. An imported record whose phone or email matches an enquiry is
  not listed (the enquiry is the buyer). The download stays one row per enquiry.
Reading the list and the download change nothing. Giving out changes only who holds a row (never its details).

- filters: the list's queries and filters (one row per buyer, imported records)
- page: the list, the country values, who leads can be given to
- giving: give many rows at once (one ticket per person)
- closing: close assignment tickets with nothing still open
- take_back: the `leads_take_back` job (enquiries with no reply in time go back)
- download: the Excel
"""

# Importing this registers the `leads_take_back` job (take_back): any import of app.services.leads_hub.<x> runs
# this first.
from app.services.leads_hub import take_back  # noqa: F401
