"""Names shared by the leads-page modules: the filter values, the row keys, the buyer (person) column."""

from app.services import lead_person_service

STATES = ("unassigned", "assigned", "closed")
KINDS = ("lead", "record")
KEYS = (
    "lead",
    "record",
    "person",
)  # person:<person_id> = every open enquiry of one buyer (one row on the page)
# website = every form (enquiry_form, price_sheet...); lead_agent = only the buyer records the KJS lead platform sent
# (R146; the others are enquiries only)
SOURCES = ("website", "koko", "internal", "lead_agent")
AGENT = "lead_agent"
AGENT_SEE = "records.lead_agent"  # the permission to see which records it sent
PERSON = lead_person_service.PERSON


MAX_ID = 2**31 - 1
