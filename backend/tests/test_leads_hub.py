"""Plan E1: the leads page. One list (enquiries + imported records), give many at once to several people (one
ticket each, rows already with someone skipped), enquiries taken back after the working days, Excel."""

import io
from datetime import datetime, timezone

from openpyxl import load_workbook
from sqlalchemy import select

from app.core.clock import local_day
from app.core.database import AsyncSessionLocal
from app.models.assignment import AssignmentItem
from app.models.batch import Batch, BuyerRecord
from app.models.lead import Lead
from app.models.leave import LeaveRequest
from app.models.notification import Notification
from app.models.ticket import Ticket
from app.models.user import User
from app.services.leads_hub import take_back
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.job_fixes import _at, _setup, take_back_3  # noqa: F401 (fixture)

URL = "/api/v1/admin/leads-hub"
BOSS = "hub@kjsindia.com"


async def _uid(email):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def _leads(*names, country="UAE", status="new", **extra) -> list[int]:
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        rows = [
            Lead(
                name=n,
                email=f"{n.lower()}@x.ae",
                phone="+971501234567",
                country=country,
                source="enquiry_form",
                status=status,
                consent=True,
                consent_at=now,
                **extra,
            )
            for n in names
        ]
        db.add_all(rows)
        await db.commit()
        return [r.id for r in rows]


async def _boss(client, *more):
    await signed_in(client, BOSS, permissions=["leads.view", "leads.assign", *more])


async def test_only_people_with_assign_leads_give(client):
    await signed_in(client, "e@kjsindia.com")
    assert (
        await client.get(URL)
    ).status_code == 200  # staff read their own + unassigned (test_leads_staff.py)
    assert (await client.get(f"{URL}/people")).status_code == 403
    assert (
        await client.post(f"{URL}/assign", json={"keys": ["lead:1"], "people": [{"user_id": 1}]}, headers=HDR)
    ).status_code == 403


async def test_one_list_with_both_kinds_and_filters(client):
    await _setup(client, "a@kjsindia.com")  # 2 imported records (coffee)
    await _leads("Omar", "Ada", country=" uae ")
    await _leads("Lena", country="Germany")
    await _boss(client)
    body = (await client.get(URL)).json()
    assert body["total"] == 5 and {r["kind"] for r in body["rows"]} == {"lead", "record"}
    uae = (await client.get(URL, params={"country": "UAE"})).json()
    assert sorted(r["name"] for r in uae["rows"]) == ["Ada", "Omar"]  # case and spaces ignored
    assert (await client.get(URL, params={"kind": "record"})).json()["total"] == 2
    assert (await client.get(URL, params={"q": "len"})).json()["rows"][0]["name"] == "Lena"
    assert (await client.get(URL, params={"q": "%"})).json()["total"] == 0  # % is a letter, not "anything"
    assert (await client.get(URL, params={"state": "lost"})).status_code == 422
    assert "Germany" in (await client.get(f"{URL}/countries")).json()


async def test_even_split_skips_rows_already_with_someone(client):
    await make_user("amit@kjsindia.com")
    ids = await _leads("A1", "A2", "A3", "A4", "A5")
    taken = await _leads("T1")
    async with AsyncSessionLocal() as db:
        (await db.get(Lead, taken[0])).assigned_to = await _uid("amit@kjsindia.com")
        await db.commit()
    await make_user("ravi@kjsindia.com")
    await make_user("priya@kjsindia.com")
    ravi, priya = await _uid("ravi@kjsindia.com"), await _uid("priya@kjsindia.com")
    await _boss(client)
    keys = [f"lead:{i}" for i in ids + taken]
    r = await client.post(
        f"{URL}/assign", json={"keys": keys, "people": [{"user_id": ravi}, {"user_id": priya}]}, headers=HDR
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["skipped"] == 1 and [g["leads"] for g in body["given"]] == [3, 2]
    async with AsyncSessionLocal() as db:
        owners = {x.id: x.assigned_to for x in (await db.scalars(select(Lead))).all()}
        tickets = (await db.scalars(select(Ticket).where(Ticket.source == "assignment"))).all()
        items = (await db.scalars(select(AssignmentItem))).all()
    assert [owners[i] for i in ids] == [ravi, ravi, ravi, priya, priya]  # in the order picked
    assert owners[taken[0]] == await _uid("amit@kjsindia.com")  # never moved
    assert len(tickets) == 2 and len(items) == 5


async def test_typed_numbers_and_running_out(client):
    ids = await _leads("A1", "A2", "A3", "A4", "A5")
    await make_user("ravi@kjsindia.com")
    await make_user("priya@kjsindia.com")
    ravi, priya = await _uid("ravi@kjsindia.com"), await _uid("priya@kjsindia.com")
    await _boss(client)
    r = await client.post(
        f"{URL}/assign",
        json={
            "keys": [f"lead:{i}" for i in ids],
            "people": [{"user_id": ravi, "count": 4}, {"user_id": priya, "count": 10}],
        },
        headers=HDR,
    )
    assert [g["leads"] for g in r.json()["given"]] == [4, 1]


async def test_nobody_off_on_leave_or_without_leads(client):
    ids = await _leads("A1")
    await make_user("off@kjsindia.com")
    await make_user("away@kjsindia.com")
    async with AsyncSessionLocal() as db:
        (await db.scalar(select(User).where(User.email == "off@kjsindia.com"))).status = "disabled"
        today = local_day(datetime.now(timezone.utc))  # the app's India day, not the server's UTC day
        db.add(
            LeaveRequest(
                user_id=await _uid("away@kjsindia.com"),
                leave_type="casual",
                start_date=today,
                end_date=today,
                reason="x",
                status="approved",
            )
        )
        await db.commit()
    await _boss(client)
    for email, code in (("off@kjsindia.com", "bad_user"), ("away@kjsindia.com", "on_leave")):
        r = await client.post(
            f"{URL}/assign",
            json={"keys": [f"person:{ids[0]}"], "people": [{"user_id": await _uid(email)}]},
            headers=HDR,
        )
        assert r.status_code == 422 and r.json()["code"] == code, email
    async with AsyncSessionLocal() as db:
        assert (await db.get(Lead, ids[0])).assigned_to is None  # nothing moved


async def test_records_go_into_the_persons_batch(client):
    await _setup(client, "a@kjsindia.com")
    await make_user("ravi@kjsindia.com")
    ravi = await _uid("ravi@kjsindia.com")
    await _boss(client)
    rows = (await client.get(URL, params={"kind": "record"})).json()["rows"]
    r = await client.post(
        f"{URL}/assign", json={"keys": [x["key"] for x in rows], "people": [{"user_id": ravi}]}, headers=HDR
    )
    assert r.json()["given"][0]["records"] == 2
    async with AsyncSessionLocal() as db:
        batch = await db.scalar(select(Batch).where(Batch.user_id == ravi))
        recs = (await db.scalars(select(BuyerRecord))).all()
    assert (
        batch.status == "open"
        and batch.size == 2
        and all(x.batch_id == batch.id and x.status == "assigned" for x in recs)
    )


async def test_the_ticket_closes_when_nothing_is_left_open(client):
    ids = await _leads("A1", "A2")
    await make_user("ravi@kjsindia.com", permissions=["leads.view"])
    ravi = await _uid("ravi@kjsindia.com")
    await _boss(client)
    r = await client.post(
        f"{URL}/assign", json={"keys": [f"lead:{i}" for i in ids], "people": [{"user_id": ravi}]}, headers=HDR
    )
    tid = r.json()["given"][0]["ticket_id"]
    await login(client, "ravi@kjsindia.com")
    for i, lead_id in enumerate(ids):
        s = await client.patch(
            f"/api/v1/employee/leads/{lead_id}",
            json={"status": "closed", "outcome": "quote_sent"},
            headers=HDR,
        )
        assert s.status_code in (200, 204), s.text
        async with AsyncSessionLocal() as db:
            t = await db.get(Ticket, tid)
        assert (t.done_at is not None) == (i == 1)  # only after the last one


async def test_an_unanswered_enquiry_goes_back_after_the_working_days(client, take_back_3):
    ids = await _leads("A1")
    await make_user("ravi@kjsindia.com")
    ravi = await _uid("ravi@kjsindia.com")
    await _boss(client)
    await client.post(
        f"{URL}/assign", json={"keys": [f"person:{ids[0]}"], "people": [{"user_id": ravi}]}, headers=HDR
    )
    async with AsyncSessionLocal() as db:
        warn = await take_back.take_back_leads(db, await _at(2))
        await db.commit()
        back = await take_back.take_back_leads(db, await _at(3))
        await db.commit()
        lead = await db.get(Lead, ids[0])
        kinds = (await db.scalars(select(Notification.kind).where(Notification.user_id == ravi))).all()
        t = await db.scalar(select(Ticket).where(Ticket.source == "assignment"))
    assert warn["leads_warned"] == 1 and back["leads_back"] == 1
    assert lead.assigned_to is None and lead.handed_at is None
    assert "lead.take_back_soon" in kinds and "lead.taken_back" in kinds and t.done_at is not None


async def test_bad_keys_and_too_many(client, monkeypatch):
    from app.core.config import ini

    await make_user("ravi@kjsindia.com")
    await _boss(client)
    ravi = await _uid("ravi@kjsindia.com")
    for bad in ("lead:1; drop", "lead:²", "lead:99999999999", "lead:0"):
        r = await client.post(
            f"{URL}/assign", json={"keys": [bad], "people": [{"user_id": ravi}]}, headers=HDR
        )
        assert r.status_code == 422 and r.json()["code"] == "bad_key", bad
    monkeypatch.setenv("KJS__LEADS__ASSIGN_MAX", "10")
    ini.reload_now()
    try:
        r = await client.post(
            f"{URL}/assign",
            json={"keys": [f"lead:{i}" for i in range(1, 12)], "people": [{"user_id": ravi}]},
            headers=HDR,
        )
        assert r.status_code == 422 and r.json()["code"] == "too_many"
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_the_download_needs_its_own_permission_and_writes_text_only(client):
    await _leads('=HYPERLINK("http://x")', "Ada")
    await _boss(client)
    assert (await client.get(f"{URL}/export")).status_code == 403
    async with AsyncSessionLocal() as db:
        boss = await db.scalar(select(User).where(User.email == BOSS))
        boss.permissions = [*boss.permissions, "leads.download"]
        await db.commit()
    r = await client.get(f"{URL}/export")
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws.max_row == 3 and all(c.data_type != "f" for row in ws.iter_rows(min_row=2) for c in row)


async def test_what_the_list_calls_unassigned_can_be_given(client):
    # A "contacted" enquiry with nobody on it (its person left) is listed as unassigned: it must be givable too
    ids = await _leads("C1", status="contacted")
    await make_user("ravi@kjsindia.com")
    await _boss(client)
    rows = (await client.get(URL, params={"state": "unassigned"})).json()["rows"]
    assert [r["key"] for r in rows] == [f"person:{ids[0]}"]
    r = await client.post(
        f"{URL}/assign",
        json={"keys": [rows[0]["key"]], "people": [{"user_id": await _uid("ravi@kjsindia.com")}]},
        headers=HDR,
    )
    assert r.json()["skipped"] == 0 and r.json()["given"][0]["leads"] == 1


async def test_the_people_list_shows_who_can_take_leads(client):
    await make_user("ravi@kjsindia.com")
    await make_user("off@kjsindia.com", status="disabled")
    await _boss(client)
    names = {p["name"] for p in (await client.get(f"{URL}/people")).json()}
    assert "ravi" in names and "off" not in names
