"""Staff on the one Leads page (13 Dec 2026): everyone with leads.view reads the list, but only buyers whose
enquiries are theirs or unassigned, and never the imported records. Giving, the people list and the Excel stay
with leads.assign (+ leads.download)."""

from datetime import datetime, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.lead import Lead
from app.models.user import User
from tests.conftest import HDR, login, make_user
from tests.test_job_fixes import _setup

HUB = "/api/v1/admin/leads-hub"


async def _uid(email):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def _lead(name, phone, owner=None, country="UAE") -> int:
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        x = Lead(name=name, phone=phone, country=country, source="enquiry_form", consent=True, consent_at=now,
                 assigned_to=await _uid(owner) if owner else None)
        db.add(x)
        await db.commit()
        return x.id


async def test_staff_see_their_own_and_unassigned_buyers_only(client):
    await make_user("ravi@kjsindia.com")
    await make_user("priya@kjsindia.com")
    await _lead("Mine", "+91 90000 10001", owner="ravi@kjsindia.com")
    await _lead("Free", "+91 90000 10002", country="Oman")
    await _lead("Hers", "+91 90000 10003", owner="priya@kjsindia.com", country="Qatar")
    await login(client, "ravi@kjsindia.com")
    body = (await client.get(HUB)).json()
    assert sorted(r["name"] for r in body["rows"]) == ["Free", "Mine"] and body["total"] == 2
    assert (await client.get(HUB, params={"state": "unassigned"})).json()["total"] == 1
    me = await _uid("ravi@kjsindia.com")
    assert [r["name"] for r in (await client.get(HUB, params={"person": me})).json()["rows"]] == ["Mine"]
    priya = await _uid("priya@kjsindia.com")
    assert (await client.get(HUB, params={"person": priya})).json()["total"] == 0  # never someone else's
    countries = (await client.get(f"{HUB}/countries")).json()
    assert "Oman" in countries and "Qatar" not in countries


async def test_staff_never_see_imported_records(client):
    await _setup(client, "a@kjsindia.com")  # 2 imported records
    await make_user("ravi@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "ravi@kjsindia.com")
    body = (await client.get(HUB)).json()
    assert body["total"] == 0 and all(r["kind"] == "lead" for r in body["rows"])


async def test_staff_cannot_give_download_or_list_people(client):
    lid = await _lead("Free", "+91 90000 10004")
    await make_user("ravi@kjsindia.com")
    await login(client, "ravi@kjsindia.com")
    me = await _uid("ravi@kjsindia.com")
    r = await client.post(f"{HUB}/assign", json={"keys": [f"person:{lid}"], "people": [{"user_id": me}]}, headers=HDR)
    assert r.status_code == 403
    assert (await client.get(f"{HUB}/people")).status_code == 403
    assert (await client.get(f"{HUB}/export")).status_code == 403
    async with AsyncSessionLocal() as db:
        assert (await db.get(Lead, lid)).assigned_to is None


async def test_admins_still_see_everyone(client):
    await make_user("priya@kjsindia.com")
    await _lead("Hers", "+91 90000 10005", owner="priya@kjsindia.com")
    await make_user("boss3@kjsindia.com", permissions=["leads.view", "leads.view_all"])
    await login(client, "boss3@kjsindia.com")
    assert [r["name"] for r in (await client.get(HUB)).json()["rows"]] == ["Hers"]
