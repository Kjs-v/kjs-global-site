"""Leads: capture from the website/Koko, reading, notes, status, hand-over.

Leads have no response timers: deadlines live on tickets (ticket_sla_service).

- intake: new leads (website / Koko, internal), tying them to the buyer's holder, reading a lead file
- bulk_import: Excel / CSV import (preview, then save)
- listing: the list, one contact, same-person check
- files: who may see / add files on a lead
- app.services.lead_service: working a lead, return_open_leads, overview numbers (moved next)
"""

# Importing this registers the lead file rules (files): any import of app.services.leads.<x> runs this first.
from app.services.leads import files  # noqa: F401
