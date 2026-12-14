"""Names shared by the leads-page modules: the filter values, the row keys, the buyer (person) column."""

from app.services import lead_person_service

STATES = ("unassigned", "assigned", "closed")
KINDS = ("lead", "record")
KEYS = (
    "lead",
    "record",
    "person",
)  # person:<person_id> = every open enquiry of one buyer (one row on the page)
SOURCES = ("website", "koko", "internal")  # website = every form (enquiry_form, price_sheet...)
PERSON = lead_person_service.PERSON


MAX_ID = 2**31 - 1
