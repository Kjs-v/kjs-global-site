"""Leads: capture from the website/Koko, reading, notes, status, hand-over.

Leads have no response timers: deadlines live on tickets (ticket_sla_service).

- intake: new leads (website / Koko, internal), tying them to the buyer's holder, reading a lead file
- bulk_import: Excel / CSV import (preview, then save)
- listing: the list, one contact, same-person check
- work: tasks on a lead, status, notes, hand over / move
- overview: numbers for the admin overview
- files: who may see / add files on a lead
- app.services.lead_service: return_open_leads (stays there: tests patch it by that name)
"""

# Importing this registers the lead file rules (files): any import of app.services.leads.<x> runs this first.
pass  # BREAK 2: lead file rules no longer registered
