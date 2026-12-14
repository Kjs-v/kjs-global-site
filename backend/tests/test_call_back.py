"""Plan C, step 2: "call back" with a date. The record waits with its person, the bell rings on the day, and with
no outcome take_back_days working days later it goes to someone else."""

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.batch import Batch, BuyerRecord
from app.models.notification import Notification
from app.services import assign_service
from app.services.attendance_service import local_day, tz
from tests.conftest import HDR, login
from tests.test_job_fixes import _setup, take_back_3  # noqa: F401 (fixture)


def _today():
    return local_day(datetime.now(timezone.utc))


def _work(n, back=False):
    """A working (non-Sunday) day n days from today; back=True looks earlier instead (to stay under a limit)."""
    d = _today() + timedelta(days=n)
    while d.weekday() == 6:
        d += timedelta(days=-1 if back else 1)
    return d


def _noon(day):
    return datetime.combine(day, time(12, 0), tzinfo=tz()).astimezone(timezone.utc)


async def _two(client, email="a@kjsindia.com"):
    (uid,) = await _setup(client, email)
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, email)
    first, second = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    return uid, first, second


async def _call_back(client, rec_id, day, note="Ring after Eid"):
    return await client.patch(
        f"/api/v1/assign/records/{rec_id}",
        json={"status": "assigned", "outcome": note, "result": "call_back", "call_back_on": str(day)},
        headers=HDR,
    )


async def test_call_back_needs_a_day_from_tomorrow_to_the_limit(client):
    _, first, _ = await _two(client)
    url = f"/api/v1/assign/records/{first['id']}"
    for day in (None, _today(), _today() - timedelta(days=1), _today() + timedelta(days=31)):
        body = {"status": "assigned", "outcome": "", "result": "call_back"}
        if day:
            body["call_back_on"] = str(day)
        r = await client.patch(url, json=body, headers=HDR)
        assert r.status_code == 422 and r.json()["code"] == "call_back_date", day
    r = await _call_back(client, first["id"], _work(30, back=True))
    assert r.status_code == 200
    rec = r.json()["record"]
    assert (
        rec["status"] == "call_back" and rec["result"] == "call_back" and rec["outcome"] == "Ring after Eid"
    )


async def test_a_call_back_doesnt_keep_the_batch_open_and_stays_workable(client):
    _, first, second = await _two(client)
    await _call_back(client, first["id"], _work(2))
    r = await client.patch(
        f"/api/v1/assign/records/{second['id']}",
        json={"status": "done", "outcome": "", "result": "quote_sent"},
        headers=HDR,
    )
    assert r.json()["batch_status"] == "done"  # the call-back no longer holds the batch
    cbs = (await client.get("/api/v1/assign/my-call-backs")).json()
    assert [c["id"] for c in cbs] == [first["id"]] and cbs[0]["due"] is False
    url = f"/api/v1/assign/records/{first['id']}"
    # Can't go back to "to do" in a finished batch (it would hang there)
    back = await client.patch(url, json={"status": "assigned", "outcome": ""}, headers=HDR)
    assert back.status_code == 409 and back.json()["code"] == "batch_closed"
    # A real result finishes it, batch stays done
    ok = await client.patch(
        url, json={"status": "done", "outcome": "Ordered", "result": "order_won"}, headers=HDR
    )
    assert ok.status_code == 200 and ok.json()["record"]["status"] == "done"
    assert ok.json()["record"]["call_back_on"] is None and ok.json()["batch_status"] == "done"
    assert (await client.get("/api/v1/assign/my-call-backs")).json() == []


async def test_someone_else_cant_touch_my_call_back(client):
    _, first, _ = await _two(client)
    await _call_back(client, first["id"], _work(2))
    from tests.conftest import make_user

    await make_user("b@kjsindia.com")
    await login(client, "b@kjsindia.com")
    r = await client.patch(
        f"/api/v1/assign/records/{first['id']}",
        json={"status": "done", "outcome": "", "result": "spam"},
        headers=HDR,
    )
    assert r.status_code == 404
    assert (await client.get("/api/v1/assign/my-call-backs")).json() == []


async def test_the_bell_rings_once_on_the_day(client):
    uid, first, _ = await _two(client)
    day = _work(1)
    await _call_back(client, first["id"], day)
    async with AsyncSessionLocal() as db:
        await assign_service.take_back(db, _noon(_today()))  # not yet
        await db.commit()
        out = await assign_service.take_back(db, _noon(day))
        await db.commit()
        assert out["call_backs_due"] == 1
        again = await assign_service.take_back(db, _noon(day))
        await db.commit()
        assert again["call_backs_due"] == 0  # once
        bells = (
            await db.scalars(
                select(Notification).where(
                    Notification.user_id == uid, Notification.kind == "record.call_back_due"
                )
            )
        ).all()
    assert len(bells) == 1


async def test_a_new_day_rings_again(client):
    _, first, _ = await _two(client)
    day = _work(1)
    await _call_back(client, first["id"], day)
    async with AsyncSessionLocal() as db:
        await assign_service.take_back(db, _noon(day))
        await db.commit()
    await _call_back(client, first["id"], _work(3), "Not in, try again")
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, first["id"])
        assert rec.call_back_rang_on is None and rec.call_back_on == _work(3)


async def test_a_forgotten_call_back_goes_to_someone_else(client, take_back_3):
    uid, first, _ = await _two(client)
    day = _work(1)
    await _call_back(client, first["id"], day)
    async with AsyncSessionLocal() as db:
        await assign_service.take_back(db, _noon(day))  # the bell
        await db.commit()
        out = await assign_service.take_back(db, _noon(day + timedelta(days=20)))
        await db.commit()
        assert out["call_backs_back"] == 1
        rec = await db.get(BuyerRecord, first["id"])
    assert rec.status == "new" and rec.batch_id is None and rec.call_back_on is None and rec.result == ""
    assert rec.returned_from == uid and "Earlier: call back" in rec.notes and "Ring after Eid" in rec.notes


async def test_a_call_back_counts_as_worked_on_the_batch(client):
    _, first, second = await _two(client)
    await _call_back(client, first["id"], _work(1))
    r = await _call_back(client, second["id"], _work(1))
    assert r.json()["batch_status"] == "done"  # a call made, never "returned"


async def test_someone_leaving_gives_their_call_backs_back(client):
    uid, first, second = await _two(client)
    await _call_back(client, first["id"], _work(1))
    await client.patch(
        f"/api/v1/assign/records/{second['id']}",
        json={"status": "done", "outcome": "", "result": "quote_sent"},
        headers=HDR,
    )
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(Batch.status).where(Batch.user_id == uid)) == "done"  # no open batch
        assert await assign_service.return_open_batch(db, uid) == 1
        await db.commit()
        rec = await db.get(BuyerRecord, first["id"])
    assert rec.status == "new" and rec.call_back_on is None and "Earlier note: Ring after Eid" in rec.notes


async def test_reopening_a_call_back_in_an_open_batch_clears_its_day(client):
    _, first, _ = await _two(client)
    await _call_back(client, first["id"], _work(1))
    r = await client.patch(
        f"/api/v1/assign/records/{first['id']}", json={"status": "assigned", "outcome": ""}, headers=HDR
    )
    rec = r.json()["record"]
    assert (
        r.status_code == 200
        and rec["status"] == "assigned"
        and rec["result"] == ""
        and rec["call_back_on"] is None
    )


async def test_never_taken_back_before_its_bell_rang(client, take_back_3):
    # The job didn't run on the day (server down a week): the first run rings, it doesn't take it away
    _, first, _ = await _two(client)
    day = _work(1)
    await _call_back(client, first["id"], day)
    async with AsyncSessionLocal() as db:
        out = await assign_service.take_back(db, _noon(day + timedelta(days=20)))
        await db.commit()
        rec = await db.get(BuyerRecord, first["id"])
    assert out["call_backs_due"] == 1 and out["call_backs_back"] == 0 and rec.status == "call_back"


async def test_a_sunday_cant_be_the_call_back_day(client):
    _, first, _ = await _two(client)
    sunday = _today() + timedelta(days=1)
    while sunday.weekday() != 6:
        sunday += timedelta(days=1)
    r = await _call_back(client, first["id"], sunday)
    assert r.status_code == 422 and r.json()["code"] == "call_back_holiday"


async def test_the_admin_overview_counts_call_backs_like_my_page(client):
    uid, first, _ = await _two(client)
    await _call_back(client, first["id"], _work(1))
    mine = (await client.get("/api/v1/assign/my-batches")).json()[0]["done"]
    await login(client, "boss@kjsindia.com")
    body = (await client.get("/api/v1/assign/overview")).json()
    (row,) = [x for x in body["staff"] if x["user_id"] == uid]
    assert mine == 1 and row["open_batch"]["done"] == 1


async def test_on_the_day_a_note_only_save_keeps_the_day(client):
    _, first, _ = await _two(client)
    await _call_back(client, first["id"], _work(1))
    async with AsyncSessionLocal() as db:  # its day has come
        rec = await db.get(BuyerRecord, first["id"])
        rec.call_back_on, rec.call_back_rang_on = _today(), _today()
        await db.commit()
    r = await _call_back(client, first["id"], _today(), "Spoke, will email Monday")
    assert r.status_code == 200 and r.json()["record"]["outcome"] == "Spoke, will email Monday"
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, first["id"])
    assert rec.call_back_on == _today() and rec.call_back_rang_on == _today()  # no second bell


async def test_a_note_after_the_bell_never_keeps_it_for_good(client, take_back_3):
    _, first, _ = await _two(client)
    await _call_back(client, first["id"], _work(1))
    async with AsyncSessionLocal() as db:  # the bell rang long ago
        rec = await db.get(BuyerRecord, first["id"])
        rec.call_back_on = rec.call_back_rang_on = _today() - timedelta(days=20)
        await db.commit()
    await _call_back(client, first["id"], _today() - timedelta(days=20), "Spoke, emailing the price list")
    async with AsyncSessionLocal() as db:
        out = await assign_service.take_back(db, _noon(_today()))
        await db.commit()
        rec = await db.get(BuyerRecord, first["id"])
    assert out["call_backs_back"] == 1 and rec.status == "new"  # a note alone: still taken back on time
    assert "Spoke, emailing the price list" in rec.notes  # its note kept for the next person


async def test_a_new_day_keeps_it(client, take_back_3):
    _, first, _ = await _two(client)
    await _call_back(client, first["id"], _work(1))
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, first["id"])
        rec.call_back_on = rec.call_back_rang_on = _today() - timedelta(days=20)
        await db.commit()
    await _call_back(client, first["id"], _work(3), "Away till Monday")
    async with AsyncSessionLocal() as db:
        out = await assign_service.take_back(db, _noon(_today()))
        await db.commit()
        rec = await db.get(BuyerRecord, first["id"])
    assert out["call_backs_back"] == 0 and rec.status == "call_back" and rec.call_back_on == _work(3)


async def test_a_warning_the_working_day_before_it_is_taken(client, take_back_3):
    from app.services.calendar_service import CalendarService, holiday_set

    uid, first, _ = await _two(client)
    day = _work(1)
    await _call_back(client, first["id"], day)
    async with AsyncSessionLocal() as db:
        await assign_service.take_back(db, _noon(day))  # the bell
        await db.commit()
        hol = await holiday_set(db, day.year - 1, day.year + 1)
        due = CalendarService.add_working_days(day, 3, hol)
        eve = due - timedelta(days=1)
        while eve.weekday() == 6 or eve in hol:
            eve -= timedelta(days=1)
        out = await assign_service.take_back(db, _noon(eve))
        await db.commit()
        again = await assign_service.take_back(db, _noon(eve))
        await db.commit()
    assert out["call_backs_warned"] == 1 and again["call_backs_warned"] == 0


async def test_no_bell_while_on_leave_it_waits_for_their_return(client):
    from app.models.leave import LeaveRequest

    uid, first, _ = await _two(client)
    day = _work(1)
    await _call_back(client, first["id"], day)
    async with AsyncSessionLocal() as db:
        db.add(
            LeaveRequest(
                user_id=uid, leave_type="casual", start_date=day, end_date=day, reason="x", status="approved"
            )
        )
        await db.commit()
        out = await assign_service.take_back(db, _noon(day))
        await db.commit()
        rec = await db.get(BuyerRecord, first["id"])
        assert out["call_backs_due"] == 0 and rec.call_back_rang_on is None
        nxt = _work((day - _today()).days + 1)
        out = await assign_service.take_back(db, _noon(nxt))
        await db.commit()
    assert out["call_backs_due"] == 1


async def test_back_to_to_do_gets_a_fresh_clock(client, take_back_3):
    _, first, _ = await _two(client)
    await _call_back(client, first["id"], _work(1))
    async with AsyncSessionLocal() as db:  # given long ago
        rec = await db.get(BuyerRecord, first["id"])
        rec.assigned_at = datetime.now(timezone.utc) - timedelta(days=20)
        await db.commit()
    await client.patch(
        f"/api/v1/assign/records/{first['id']}", json={"status": "assigned", "outcome": ""}, headers=HDR
    )
    async with AsyncSessionLocal() as db:
        await assign_service.take_back(db, _noon(_today()))
        await db.commit()
        rec = await db.get(BuyerRecord, first["id"])
    assert rec.status == "assigned"  # not taken back at once
