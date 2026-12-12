"""Job fixes (plan A): take-back after N working days, fresh records first, returned batches don't count,
leave doesn't switch "receiving tasks" off, disabled people get no SLA bells, purge jobs."""

from datetime import datetime, time, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.batch import Batch, BuyerRecord
from app.models.lead import Lead
from app.models.notification import Notification
from app.models.user import User
from app.services import assign_service, lead_service
from app.services.attendance_service import local_day
from app.services.calendar_service import CalendarService, holiday_set
from tests.conftest import HDR, login, make_user
from tests.test_leads_sla import _new_lead, ist, sla_20_60_10  # noqa: F401 (fixture)

CSV = "Company,Email,Category\nAl Noor,omar@alnoor.ae,coffee\nLagos Foods,ada@lagos.ng,coffee\n"
MORE = "Company,Email,Category\nDubai Mart,x@dm.ae,coffee\nCairo Beans,y@cb.eg,coffee\n"


@pytest.fixture
def take_back_3(monkeypatch):
    monkeypatch.setenv("KJS__ASSIGN__TAKE_BACK_DAYS", "3")
    ini.reload_now()
    yield
    monkeypatch.undo()
    ini.reload_now()


async def _uid(email):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def _setup(client, *emails, csv=CSV):
    """boss imports, each person gets coffee and checks in today."""
    await make_user("boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "boss@kjsindia.com")
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    assert r.status_code == 201, r.text
    ids = []
    for e in emails:
        await make_user(e)
        uid = await _uid(e)
        ids.append(uid)
        await login(client, "boss@kjsindia.com")
        await client.post(f"/api/v1/assign/staff/{uid}/categories", json={"categories": ["coffee"]}, headers=HDR)
        await login(client, e)
        await client.post("/api/v1/attendance/check-in", headers=HDR)
    await login(client, "boss@kjsindia.com")
    return ids


async def _at(working_days: int) -> datetime:
    """Late morning (IST) of the day `working_days` working days after today."""
    async with AsyncSessionLocal() as db:
        today = local_day(datetime.now(timezone.utc))
        hol = await holiday_set(db, today.year - 1, today.year + 1)
    day = CalendarService.add_working_days(today, working_days, hol)
    return datetime.combine(day, time(6, 0), tzinfo=timezone.utc)  # 11:30 IST


async def test_take_back_after_working_days_with_one_warning(client, take_back_3):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        assert (await assign_service.run(db))["batches"] == 1
    async with AsyncSessionLocal() as db:
        early = await assign_service.take_back(db, await _at(1))
        warn = await assign_service.take_back(db, await _at(2))
        await db.commit()
        again = await assign_service.take_back(db, await _at(2))  # same day: no second bell
        await db.commit()
    pick = lambda d: {k: d[k] for k in ("taken_back", "warned")}  # noqa: E731 (call-back counts: test_call_back)
    assert (pick(early), pick(warn), pick(again)) == (
        {"taken_back": 0, "warned": 0},
        {"taken_back": 0, "warned": 1},
        {"taken_back": 0, "warned": 0},
    )
    async with AsyncSessionLocal() as db:
        back = await assign_service.take_back(db, await _at(3))
        await db.commit()
        batch = await db.scalar(select(Batch).where(Batch.user_id == a))
        recs = (await db.scalars(select(BuyerRecord))).all()
        kinds = (await db.scalars(select(Notification.kind).where(Notification.user_id == a))).all()
    assert back["taken_back"] == 2 and batch.status == "returned"
    assert {(r.status, r.batch_id, r.returned_from) for r in recs} == {("new", None, a)}
    assert kinds.count("batch.take_back_soon") == 1 and kinds.count("batch.taken_back") == 1


async def test_worked_records_are_never_taken_back(client, take_back_3):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, second = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    await client.patch(f"/api/v1/assign/records/{first['id']}", json={"status": "done", "outcome": "Quote"}, headers=HDR)
    async with AsyncSessionLocal() as db:
        back = await assign_service.take_back(db, await _at(3))
        await db.commit()
        done = await db.get(BuyerRecord, first["id"])
        gone = await db.get(BuyerRecord, second["id"])
        batch = await db.get(Batch, done.batch_id)
    assert back["taken_back"] == 1
    assert done.status == "done" and done.batch_id is not None  # finished work stays where it is
    assert gone.status == "new" and gone.batch_id is None
    assert batch.status == "done"  # partly worked: not "returned" (that means none of it was worked)


async def test_fresh_first_and_never_back_to_the_same_person(client, monkeypatch):
    monkeypatch.setenv("KJS__ASSIGN__BATCH_SIZE", "1")
    ini.reload_now()
    try:
        a, b = await _setup(client, "a@kjsindia.com", "b@kjsindia.com")
        async with AsyncSessionLocal() as db:
            recs = (await db.scalars(select(BuyerRecord).order_by(BuyerRecord.id))).all()
            old = recs[0]  # lowest id: would be picked first if age were the only rule
            old.returned_at, old.returned_from = datetime.now(timezone.utc), a
            await db.commit()
            await assign_service.run(db)
            got = {
                r.batch_id and (await db.get(Batch, r.batch_id)).user_id: r.id
                for r in (await db.scalars(select(BuyerRecord).where(BuyerRecord.status == "assigned"))).all()
            }
        # a runs first (lower id): gets the fresh one; b gets the taken-back one (it came from a, not b)
        assert got == {a: recs[1].id, b: old.id}
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_a_returned_batch_does_not_use_up_the_day(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        assert (await assign_service.run(db))["batches"] == 1
        await assign_service.return_open_batch(db, a)
        await db.commit()
    await client.post("/api/v1/assign/import", files={"file": ("m.csv", MORE.encode(), "text/csv")}, headers=HDR)
    async with AsyncSessionLocal() as db:
        again = await assign_service.run(db)
    assert again["batches"] == 1  # max_batches_per_day = 1 would have blocked this before


async def test_leave_no_longer_switches_receiving_tasks_off(client):
    from app.models.leave import LeaveRequest
    from app.services import leave_service

    await make_user("admin@kjsindia.com", role="admin")
    await make_user("a@kjsindia.com")
    a = await _uid("a@kjsindia.com")
    today = local_day(datetime.now(timezone.utc))
    async with AsyncSessionLocal() as db:
        req = LeaveRequest(user_id=a, leave_type="casual", start_date=today, end_date=today, reason="x")
        db.add(req)
        await db.commit()
        admin = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
        await leave_service.decide_leave(db, admin, req.id, True)
        await db.commit()
        user = await db.get(User, a, populate_existing=True)
    assert user.is_available is True  # was switched off for good before (nothing switched it back on)


async def test_disabled_owner_gets_no_sla_bell(client, sla_20_60_10):  # noqa: F811
    await make_user("admin@kjsindia.com", role="admin")
    await make_user("gone@kjsindia.com", status="disabled")
    gone = await _uid("gone@kjsindia.com")
    lead_id = await _new_lead(client, ist("2026-10-26", "10:00"))
    async with AsyncSessionLocal() as db:
        (await db.get(Lead, lead_id)).assigned_to = gone
        await db.commit()
        result = await lead_service.sla_check(db, now=ist("2026-10-26", "10:45"))
        await db.commit()
        told = (await db.scalars(select(Notification.user_id).where(Notification.kind == "lead.sla_breach"))).all()
    assert result["escalated"] == 1 and told and gone not in told


async def test_a_note_restarts_the_clock_but_never_keeps_a_record_for_good(client, take_back_3):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, _ = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    r = await client.patch(
        f"/api/v1/assign/records/{first['id']}",
        json={"status": "assigned", "outcome": "Call back Friday"},
        headers=HDR,
    )
    assert r.status_code == 200, r.text
    async with AsyncSessionLocal() as db:  # the note was written two working days later
        rec = await db.get(BuyerRecord, first["id"])
        rec.updated_at = await _at(2)
        await db.commit()
    async with AsyncSessionLocal() as db:
        back = await assign_service.take_back(db, await _at(3))
        await db.commit()
        kept = await db.get(BuyerRecord, first["id"])
        assert back["taken_back"] == 1  # only the one with nothing written on it
        assert kept.status == "assigned" and kept.outcome == "Call back Friday"
        later = await assign_service.take_back(db, await _at(5))  # 3 working days after the note
        await db.commit()
        gone = await db.get(BuyerRecord, first["id"], populate_existing=True)
        batch = await db.scalar(select(Batch).where(Batch.user_id == a))
    assert later["taken_back"] == 1 and gone.status == "new" and gone.outcome == ""
    assert "Earlier note: Call back Friday" in gone.notes  # never lost
    assert batch.status != "open"  # the batch ends: its person can get a new one


async def test_the_previous_holder_gets_it_back_when_nobody_else_can(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
        await assign_service.return_open_batch(db, a)
        await db.commit()
        same_day = await assign_service.run(db)  # not straight back the moment they were taken
        for r in (await db.scalars(select(BuyerRecord))).all():
            r.returned_at = r.returned_at - timedelta(days=1)
        await db.commit()
        later = await assign_service.run(db)
    assert same_day["batches"] == 0
    assert later["given"] == [{"user_id": a, "name": "a", "records": 2}]  # not stuck in the pool for ever


async def test_leave_approved_after_check_in_means_no_batch(client):
    from app.models.leave import LeaveRequest
    from app.services import leave_service

    await make_user("admin@kjsindia.com", role="admin")
    (a,) = await _setup(client, "a@kjsindia.com")  # checked in today
    today = local_day(datetime.now(timezone.utc))
    async with AsyncSessionLocal() as db:
        req = LeaveRequest(user_id=a, leave_type="sick", start_date=today, end_date=today, reason="ill")
        db.add(req)
        await db.commit()
        admin = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
        await leave_service.decide_leave(db, admin, req.id, True)
        await db.commit()
        assert (await assign_service.run(db))["batches"] == 0


async def test_approved_leave_stops_the_take_back_clock(client, take_back_3):
    from app.models.leave import LeaveRequest

    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
        start, end = (await _at(1)).date(), (await _at(2)).date()
        db.add(LeaveRequest(user_id=a, leave_type="casual", start_date=start, end_date=end, reason="x", status="approved"))
        await db.commit()
        during = await assign_service.take_back(db, await _at(3))  # 3 working days, but 2 of them on leave
        await db.commit()
        after = await assign_service.take_back(db, await _at(5))
        await db.commit()
    assert during["taken_back"] == 0 and after["taken_back"] == 2


async def test_an_update_to_a_record_taken_back_meanwhile_is_refused(client, take_back_3):
    """The click read the record before the take-back moved it: the write must not land on it."""
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, second = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    # 1 done keeps the batch open after the take-back of the other... then try to update the taken one
    await client.patch(f"/api/v1/assign/records/{first['id']}", json={"status": "assigned", "outcome": "Note"}, headers=HDR)
    async with AsyncSessionLocal() as db:
        await assign_service.take_back(db, await _at(3))
        await db.commit()
    r = await client.patch(f"/api/v1/assign/records/{second['id']}", json={"status": "done", "outcome": "x"}, headers=HDR)
    assert r.status_code in (404, 409)
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, second["id"])
    assert rec.status == "new" and rec.outcome == ""


async def test_undo_gets_a_fresh_take_back_clock(client, take_back_3):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, _ = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    url = f"/api/v1/assign/records/{first['id']}"
    await client.patch(url, json={"status": "done", "outcome": "x"}, headers=HDR)
    async with AsyncSessionLocal() as db:  # given long ago
        rec = await db.get(BuyerRecord, first["id"])
        rec.assigned_at = rec.assigned_at.replace(year=rec.assigned_at.year - 1)
        await db.commit()
    await client.patch(url, json={"status": "assigned", "outcome": ""}, headers=HDR)  # undo
    async with AsyncSessionLocal() as db:
        await assign_service.take_back(db, await _at(1))
        await db.commit()
        rec = await db.get(BuyerRecord, first["id"])
    assert rec.status == "assigned"  # not taken back at once
