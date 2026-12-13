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
    assert s["leads_people"] == 2  # same email = one person, as the Leads page groups them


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


# ---------- No lead timers (tickets carry the deadlines) ----------


async def test_the_overview_has_no_overdue_leads_number(client):
    s = (await _stats(client, "mgr@kjsindia.com")).json()
    assert "leads_overdue" not in s
