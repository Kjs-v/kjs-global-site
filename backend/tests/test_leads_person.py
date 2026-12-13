"""One buyer = one person (decided by Vineet, 13 Dec 2026): enquiries with the same phone or email are one person,
one row on the Leads page; a buyer already with someone gets their new enquiries straight to that person; giving,
moving and taking back act on the whole buyer; an imported record that matches an enquiry is not listed twice."""

from datetime import datetime, timezone

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.assignment import AssignmentItem
from app.models.lead import Lead, LeadNote
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.lead import LeadIn
from app.services import lead_person_service, lead_service, leads_hub_service
from tests.conftest import HDR, login, make_user
from tests.test_job_fixes import _at, _setup, take_back_3  # noqa: F401 (fixture)

HUB = "/api/v1/admin/leads-hub"
BOSS = "boss2@kjsindia.com"
PHONE = "+971 50 123 4821"


async def _uid(email):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def _web(name="Sara", phone=PHONE, email=None, source="enquiry_form") -> int:
    """A website enquiry, saved the way the site saves it (so it is tied to its buyer)."""
    async with AsyncSessionLocal() as db:
        data = LeadIn(name=name, phone=phone, email=email, consent=True, source=source)
        lead = await lead_service.create(
            db, data, ip_hash=None, rate_key=f"t-{datetime.now().timestamp()}-{name}"
        )
        return lead.id


async def _lead(lead_id) -> Lead:
    async with AsyncSessionLocal() as db:
        return await db.get(Lead, lead_id)


async def _give(lead_id, email):
    async with AsyncSessionLocal() as db:
        x = await db.get(Lead, lead_id)
        x.assigned_to = await _uid(email)
        await db.commit()


async def _boss(client):
    await make_user(BOSS, permissions=["leads.view", "leads.view_all", "leads.assign"])
    await login(client, BOSS)


async def test_same_phone_or_email_is_one_row(client):
    a = await _web("Sara", email="sara@buyer.ae")
    b = await _web("Sara K", phone="+91 90000 77777", email="SARA@buyer.ae")  # same email, other case
    c = await _web("Other", phone="+91 90000 22222")
    assert (await _lead(a)).person_id == (await _lead(b)).person_id == a
    assert (await _lead(c)).person_id == c
    await _boss(client)
    body = (await client.get(HUB)).json()
    assert body["total"] == 2
    sara = next(r for r in body["rows"] if r["key"] == f"person:{a}")
    assert sara["enquiries"] == 2 and sara["id"] == b  # the newest enquiry is the one shown and opened


async def test_a_third_enquiry_joins_two_buyers_into_one(client):
    a = await _web("Buyer A", phone="+91 90000 33333")
    b = await _web("Buyer B", phone="+91 90000 88888", email="b@x.ae")
    assert (await _lead(b)).person_id == b
    c = await _web("Buyer C", phone="+91 90000 33333", email="b@x.ae")  # ties A and B together
    assert {(await _lead(x)).person_id for x in (a, b, c)} == {a}


async def test_a_new_enquiry_from_a_held_buyer_goes_to_the_holder(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    first = await _web("Sara")
    await _give(first, "ravi@kjsindia.com")
    second = await _web("Sara again")
    x = await _lead(second)
    assert x.assigned_to == await _uid("ravi@kjsindia.com") and x.handed_at is not None
    async with AsyncSessionLocal() as db:
        note = await db.scalar(
            select(LeadNote.text).where(LeadNote.lead_id == second, LeadNote.kind == "handover")
        )
        item = await db.scalar(select(AssignmentItem).where(AssignmentItem.lead_id == second))
    assert "already with them" in note
    assert item is not None and item.user_id == x.assigned_to  # on a ticket: deadlines follow the buyer


async def test_no_holder_when_the_holder_is_switched_off(client):
    await make_user("gone@kjsindia.com", status="disabled", permissions=["leads.view"])
    one = await _web("Sara")
    await _give(one, "gone@kjsindia.com")
    assert (await _lead(await _web("Sara 2"))).assigned_to is None  # stays unassigned, as before the rule


async def test_staff_typing_in_a_held_buyer_sends_it_to_the_holder(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    first = await _web("Sara")
    await _give(first, "ravi@kjsindia.com")
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    await login(client, "priya@kjsindia.com")
    r = await client.post("/api/v1/employee/leads", json={"name": "Sara", "phone": PHONE}, headers=HDR)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["moved_to"] == "ravi"  # make_user names people after their email
    assert (await _lead(body["id"])).assigned_to == await _uid("ravi@kjsindia.com")


async def test_staff_typing_in_a_free_buyer_keeps_it_and_takes_the_free_ones(client):
    free = await _web("Sara")
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    await login(client, "priya@kjsindia.com")
    r = await client.post("/api/v1/employee/leads", json={"name": "Sara", "phone": PHONE}, headers=HDR)
    assert r.status_code == 201 and r.json()["moved_to"] is None
    priya = await _uid("priya@kjsindia.com")
    assert (await _lead(r.json()["id"])).assigned_to == priya
    assert (await _lead(free)).assigned_to == priya  # one buyer, one person


async def test_import_sends_held_buyers_to_their_holder_and_counts_them(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    first = await _web("Sara")
    await _give(first, "ravi@kjsindia.com")
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    await login(client, "priya@kjsindia.com")
    rows = [{"name": "Sara", "phone": PHONE}, {"name": "New One", "phone": "+91 90000 55555"}]
    r = await client.post("/api/v1/employee/leads/import", json={"leads": rows}, headers=HDR)
    assert r.status_code == 201, r.text
    assert r.json()["created"] == 2 and sum(r.json()["moved"].values()) == 1


async def test_giving_a_buyer_gives_every_open_enquiry_to_one_person(client):
    a = await _web("Sara")
    b = await _web("Sara again")
    closed = await _web("Sara old")
    async with AsyncSessionLocal() as db:
        (await db.get(Lead, closed)).status = "closed"
        await db.commit()
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    ravi, priya = await _uid("ravi@kjsindia.com"), await _uid("priya@kjsindia.com")
    await _boss(client)
    r = await client.post(
        f"{HUB}/assign",
        json={"keys": [f"person:{a}"], "people": [{"user_id": ravi}, {"user_id": priya}]},
        headers=HDR,
    )
    assert r.status_code == 200, r.text
    assert [g["leads"] for g in r.json()["given"]] == [2]  # both open enquiries, one person, never split
    assert (await _lead(a)).assigned_to == (await _lead(b)).assigned_to == ravi
    assert (await _lead(closed)).assigned_to is None  # a closed one stays history
    async with AsyncSessionLocal() as db:
        n = await db.scalar(select(func.count()).select_from(Ticket).where(Ticket.source == "assignment"))
    assert n == 1


async def test_a_buyer_with_someone_is_skipped_even_by_an_old_enquiry_key(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    a = await _web("Sara")
    await _give(a, "ravi@kjsindia.com")
    async with (
        AsyncSessionLocal() as db
    ):  # old data: a second enquiry of hers still free (from before the rule)
        now = datetime.now(timezone.utc)
        x = Lead(name="Sara", phone=PHONE, source="enquiry_form", consent=True, consent_at=now, person_id=a)
        db.add(x)
        await db.commit()
        free_id = x.id
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    await _boss(client)
    r = await client.post(
        f"{HUB}/assign",
        json={"keys": [f"lead:{free_id}"], "people": [{"user_id": await _uid("priya@kjsindia.com")}]},
        headers=HDR,
    )
    assert r.json()["skipped"] == 1 and r.json()["given"] == []
    unassigned = (await client.get(HUB, params={"state": "unassigned"})).json()
    assert unassigned["total"] == 0  # she is "with someone", never offered again


async def test_the_job_joins_a_split_buyer_to_the_holder(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    a = await _web("Sara")
    await _give(a, "ravi@kjsindia.com")
    async with AsyncSessionLocal() as db:
        now = datetime.now(timezone.utc)
        x = Lead(name="Sara", phone=PHONE, source="koko", consent=True, consent_at=now, person_id=a)
        db.add(x)
        await db.commit()
        free_id = x.id
    async with AsyncSessionLocal() as db:
        out = await leads_hub_service.take_back_leads(db, datetime.now(timezone.utc))
        await db.commit()
    assert out["leads_joined"] == 1
    assert (await _lead(free_id)).assigned_to == await _uid("ravi@kjsindia.com")


async def test_move_moves_every_open_enquiry_of_the_buyer(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    a = await _web("Sara")
    b = await _web("Sara again")
    await _boss(client)
    ravi, priya = await _uid("ravi@kjsindia.com"), await _uid("priya@kjsindia.com")
    r = await client.post(
        f"{HUB}/assign", json={"keys": [f"person:{a}"], "people": [{"user_id": ravi}]}, headers=HDR
    )
    tid = r.json()["given"][0]["ticket_id"]
    r = await client.post(f"/api/v1/admin/leads/{b}/assign", json={"user_id": priya}, headers=HDR)
    assert r.status_code == 204, r.text
    assert (await _lead(a)).assigned_to == (await _lead(b)).assigned_to == priya
    async with AsyncSessionLocal() as db:
        old = await db.get(Ticket, tid)
        new = await db.scalar(
            select(func.count()).select_from(AssignmentItem).where(AssignmentItem.user_id == priya)
        )
    assert old.done_at is not None  # Ravi's ticket had nothing left: closed by itself
    assert new == 2  # Priya's ticket holds both


async def test_an_owner_hands_over_only_what_they_hold(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    await make_user("amit@kjsindia.com", permissions=["leads.view"])
    a = await _web("Sara")
    b = await _web("Sara again")
    await _give(a, "ravi@kjsindia.com")
    await _give(b, "amit@kjsindia.com")  # old data: two holders
    await login(client, "ravi@kjsindia.com")
    r = await client.post(
        f"/api/v1/employee/leads/{a}/handover",
        json={"user_id": await _uid("priya@kjsindia.com")},
        headers=HDR,
    )
    assert r.status_code == 204, r.text
    assert (await _lead(a)).assigned_to == await _uid("priya@kjsindia.com")
    assert (await _lead(b)).assigned_to == await _uid("amit@kjsindia.com")  # not Ravi's to move


async def test_take_back_is_by_buyer_and_never_while_one_is_answered(client, take_back_3):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    a = await _web("Sara")
    b = await _web("Sara again")
    await _boss(client)
    ravi = await _uid("ravi@kjsindia.com")
    await client.post(
        f"{HUB}/assign", json={"keys": [f"person:{a}"], "people": [{"user_id": ravi}]}, headers=HDR
    )
    async with AsyncSessionLocal() as db:
        (await db.get(Lead, b)).status = "contacted"  # Ravi answered one: he is working the buyer
        await db.commit()
    async with AsyncSessionLocal() as db:
        out = await leads_hub_service.take_back_leads(db, await _at(3))
        await db.commit()
    assert out["leads_back"] == 0 and (await _lead(a)).assigned_to == ravi
    async with AsyncSessionLocal() as db:
        (await db.get(Lead, b)).status = "new"
        await db.commit()
    async with AsyncSessionLocal() as db:
        out = await leads_hub_service.take_back_leads(db, await _at(3))
        await db.commit()
    assert out["leads_back"] == 2  # both together, never one of two
    assert (await _lead(a)).assigned_to is None and (await _lead(b)).assigned_to is None


async def test_source_filter_and_records_matching_an_enquiry(client):
    await _setup(client, "a@kjsindia.com")  # imported records: omar@alnoor.ae, ada@lagos.ng
    await _web("Omar", phone="+91 90000 99999", email="Omar@AlNoor.ae")  # the same buyer as a record
    await _web("Koko buyer", phone="+91 90000 66666", source="koko")
    await _boss(client)
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == BOSS))
        u.permissions = list(u.permissions or []) + ["assign.manage"]
        await db.commit()
    body = (await client.get(HUB)).json()
    names = sorted(r["name"] for r in body["rows"])
    assert "Al Noor" not in names and "Omar" in names  # the record is not listed twice
    koko = (await client.get(HUB, params={"source": "koko"})).json()
    assert [r["name"] for r in koko["rows"]] == ["Koko buyer"]
    web = (await client.get(HUB, params={"source": "website"})).json()
    assert {r["kind"] for r in web["rows"]} == {"lead"} and "Koko buyer" not in [
        r["name"] for r in web["rows"]
    ]
    assert (await client.get(HUB, params={"source": "fax"})).status_code == 422


async def test_lead_page_lists_the_buyers_enquiries(client):
    a = await _web("Sara")
    b = await _web("Sara again")
    await _boss(client)
    body = (await client.get(f"/api/v1/employee/contacts/{a}")).json()
    assert sorted(e["id"] for e in body["enquiries"]) == sorted([a, b])


async def test_keys_of_ignores_short_numbers_and_blank_email():
    assert lead_person_service.keys_of("12345", "") == []
    assert lead_person_service.keys_of("+91 98765-43210", "A@B.com") == ["p:919876543210", "e:a@b.com"]


async def test_a_buyer_twice_in_a_file_goes_whole_to_the_holder(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    first = await _web("Sara")
    await _give(first, "ravi@kjsindia.com")
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    await login(client, "priya@kjsindia.com")
    rows = [{"name": "Sara", "phone": PHONE}, {"name": "Sara K", "phone": PHONE}]
    r = await client.post("/api/v1/employee/leads/import", json={"leads": rows}, headers=HDR)
    assert r.status_code == 201, r.text
    assert r.json()["moved"] == {"ravi": 2}  # never split between Ravi and the importer
    ravi = await _uid("ravi@kjsindia.com")
    for lid in r.json()["lead_ids"]:
        assert (await _lead(lid)).assigned_to == ravi


async def test_take_back_never_takes_a_lead_that_was_not_on_the_clock(client, take_back_3):
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    await login(client, "priya@kjsindia.com")
    own = (
        await client.post("/api/v1/employee/leads", json={"name": "Sara", "phone": PHONE}, headers=HDR)
    ).json()["id"]
    web = await _web("Sara again")  # joins Priya, on the clock
    priya = await _uid("priya@kjsindia.com")
    assert (await _lead(web)).assigned_to == priya and (await _lead(own)).handed_at is None
    async with AsyncSessionLocal() as db:
        out = await leads_hub_service.take_back_leads(db, await _at(3))
        await db.commit()
    assert out["leads_back"] == 0
    assert (await _lead(own)).assigned_to == priya and (await _lead(web)).assigned_to == priya


async def test_reopening_or_taking_is_refused_while_the_buyer_is_with_someone_else(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    old = await _web("Sara")
    await _give(old, "ravi@kjsindia.com")
    async with AsyncSessionLocal() as db:
        x = await db.get(Lead, old)
        x.status, x.outcome = "closed", "not_interested"
        await db.commit()
    new = await _web("Sara again")
    await _give(new, "priya@kjsindia.com")  # an admin moved the buyer to Priya
    await login(client, "ravi@kjsindia.com")
    r = await client.patch(f"/api/v1/employee/leads/{old}", json={"status": "contacted"}, headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "buyer_with_colleague"
    assert (await _lead(old)).status == "closed"


async def test_an_owner_always_works_their_own_open_enquiry(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    await make_user("amit@kjsindia.com", permissions=["leads.view"])
    a = await _web("Sara")
    b = await _web("Sara again")
    await _give(a, "ravi@kjsindia.com")
    await _give(b, "amit@kjsindia.com")  # two holders (old data / a merge)
    await login(client, "ravi@kjsindia.com")
    r = await client.patch(f"/api/v1/employee/leads/{a}", json={"status": "contacted"}, headers=HDR)
    assert r.status_code == 204, r.text


async def test_a_hand_over_never_splits_a_buyer(client):
    for e in ("ravi", "priya", "amit"):
        await make_user(f"{e}@kjsindia.com", permissions=["leads.view"])
    held = await _web("Sara")
    await _give(held, "ravi@kjsindia.com")
    async with AsyncSessionLocal() as db:  # a free enquiry of hers (old data)
        x = Lead(
            name="Sara",
            phone=PHONE,
            source="koko",
            consent=True,
            consent_at=datetime.now(timezone.utc),
            person_id=held,
        )
        db.add(x)
        await db.commit()
        free_id = x.id
    await login(client, "priya@kjsindia.com")
    r = await client.post(
        f"/api/v1/employee/leads/{free_id}/handover",
        json={"user_id": await _uid("amit@kjsindia.com")},
        headers=HDR,
    )
    assert r.status_code == 409 and r.json()["code"] == "buyer_with_colleague"
    assert (await _lead(free_id)).assigned_to is None


async def test_a_switched_off_holder_does_not_keep_the_buyer_from_being_given(client):
    await make_user("gone@kjsindia.com", permissions=["leads.view"])
    await make_user("priya@kjsindia.com", permissions=["leads.view"])
    old = await _web("Sara")
    await _give(old, "gone@kjsindia.com")
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == "gone@kjsindia.com"))
        u.status = "disabled"  # switched off with an old lead still on them
        await db.commit()
    new = await _web("Sara again")
    await _boss(client)
    assert (await client.get(HUB, params={"state": "unassigned"})).json()["total"] == 1
    r = await client.post(
        f"{HUB}/assign",
        json={"keys": [f"person:{old}"], "people": [{"user_id": await _uid("priya@kjsindia.com")}]},
        headers=HDR,
    )
    assert r.json()["given"][0]["leads"] == 1 and (await _lead(new)).assigned_to == await _uid(
        "priya@kjsindia.com"
    )


async def test_moving_to_the_person_who_has_it_adds_nothing_twice(client):
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    a = await _web("Sara")
    await _boss(client)
    ravi = await _uid("ravi@kjsindia.com")
    await client.post(
        f"{HUB}/assign", json={"keys": [f"person:{a}"], "people": [{"user_id": ravi}]}, headers=HDR
    )
    assert (
        await client.post(f"/api/v1/admin/leads/{a}/assign", json={"user_id": ravi}, headers=HDR)
    ).status_code == 204
    async with AsyncSessionLocal() as db:
        n = await db.scalar(
            select(func.count()).select_from(AssignmentItem).where(AssignmentItem.lead_id == a)
        )
    assert n == 1


async def test_placeholder_numbers_never_make_strangers_one_buyer():
    assert lead_person_service.keys_of("0000000000", "") == []
    assert lead_person_service.keys_of("123-456-7890", "") == []
