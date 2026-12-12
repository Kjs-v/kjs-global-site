"""Admin overview: "14 enquiries from 5 people". leads_people counts people the way the Leads page groups them."""

from datetime import datetime, timezone

from app.core.database import AsyncSessionLocal
from app.models.lead import Lead
from tests.conftest import login, make_user

VIEW_ALL = ["leads.view", "staff.approve", "leads.view_all"]


async def _leads(*people: tuple[str, str]) -> None:
    """One lead per (email, phone)."""
    async with AsyncSessionLocal() as db:
        for email, phone in people:
            db.add(
                Lead(
                    source="enquiry_form",
                    name="Test buyer",
                    email=email,
                    phone=phone,
                    consent=True,
                    consent_at=datetime.now(timezone.utc),
                )
            )
        await db.commit()


async def _stats(client, email: str, perms: list[str] | None = VIEW_ALL, role: str = "employee"):
    await make_user(email, permissions=perms, role=role)
    await login(client, email)
    return await client.get("/api/v1/admin/stats")


async def test_same_phone_or_email_is_one_person(client):
    await _leads(
        ("a@buyer.com", "+91 98765 43210"),
        ("A@Buyer.com", ""),  # same email, other case: same person
        ("other@buyer.com", "+91 98765-43210"),  # same phone, written differently: same person
        ("b@buyer.com", ""),
        ("", "+1 555 0100"),
    )
    s = (await _stats(client, "mgr@kjsindia.com")).json()
    assert s["leads_total"] == 5 and s["leads_people"] == 3


async def test_linked_through_a_third_lead_is_one_person(client):
    # A and B share a phone, B and C an email: all three are one person (as on the Leads page)
    await _leads(("a@x.com", "9876543210"), ("b@x.com", "9876543210"), ("b@x.com", "1111111111"))
    assert (await _stats(client, "mgr@kjsindia.com")).json()["leads_people"] == 1


async def test_no_leads_is_zero_people(client):
    s = (await _stats(client, "mgr@kjsindia.com")).json()
    assert s["leads_total"] == 0 and s["leads_people"] == 0


async def test_short_numbers_and_empty_contacts_are_not_merged(client):
    # Under 6 digits is not a phone number, and empty emails never match: two people
    await _leads(("", "12345"), ("", "12345"))
    assert (await _stats(client, "mgr@kjsindia.com")).json()["leads_people"] == 2


async def test_the_overview_matches_the_leads_page(client):
    await _leads(("a@x.com", ""), ("a@x.com", ""), ("c@x.com", ""))
    s = (await _stats(client, "boss@kjsindia.com", perms=None, role="admin")).json()
    contacts = (await client.get("/api/v1/employee/contacts")).json()
    assert s["leads_people"] == len(contacts) == 2


# ---------- Must fail ----------


async def test_hidden_without_view_all(client):
    await _leads(("a@x.com", ""))
    s = (await _stats(client, "appr@kjsindia.com", perms=["leads.view", "staff.approve"])).json()
    assert s["leads_people"] is None and s["leads_total"] is None


async def test_refused_without_staff_approve(client):
    r = await _stats(client, "emp@kjsindia.com", perms=["leads.view", "leads.view_all"])
    assert r.status_code == 403


async def test_refused_when_logged_out(client):
    assert (await client.get("/api/v1/admin/stats")).status_code == 401


# ---------- Needs you: overdue leads (leads_overdue) ----------


async def _aged(*rows: tuple[str, int]) -> None:
    """Leads with a status, made `minutes` ago (a weekday morning is not guaranteed, so very old = overdue)."""
    from datetime import timedelta

    async with AsyncSessionLocal() as db:
        for status, minutes in rows:
            db.add(
                Lead(
                    source="enquiry_form",
                    name="Test buyer",
                    status=status,
                    consent=True,
                    consent_at=datetime.now(timezone.utc),
                    created_at=datetime.now(timezone.utc) - timedelta(minutes=minutes),
                )
            )
        await db.commit()


async def test_overdue_counts_only_open_leads_past_their_deadline(client):
    month = 60 * 24 * 30
    await _aged(("new", month), ("contacted", month), ("closed", month), ("new", 0))
    s = (await _stats(client, "mgr@kjsindia.com")).json()
    assert s["leads_overdue"] == 2  # the closed one and the brand-new one are not overdue


async def test_overdue_is_zero_with_no_leads(client):
    assert (await _stats(client, "mgr@kjsindia.com")).json()["leads_overdue"] == 0


async def test_overdue_hidden_without_view_all(client):
    await _aged(("new", 60 * 24 * 30))
    s = (await _stats(client, "appr@kjsindia.com", perms=["leads.view", "staff.approve"])).json()
    assert s["leads_overdue"] is None
