"""Edge cases for the job fixes (take-back) and the Background jobs page: odd inputs, odd days, repeats."""

from datetime import datetime, time, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import ini
from app.core.config.ini_models import AssignIni
from app.core.database import AsyncSessionLocal
from app.models.batch import Batch, BuyerRecord
from app.models.calendar import Holiday
from app.services import assign_service
from app.services.attendance_service import local_day
from app.services.calendar_service import CalendarService
from tests.conftest import HDR, login, make_user
from tests.test_job_fixes import _at, _setup, take_back_3  # noqa: F401 (fixture)


def _noon(day) -> datetime:
    return datetime.combine(day, time(6, 30), tzinfo=timezone.utc)  # 12:00 IST


# ---------- Config ----------
@pytest.mark.parametrize("bad", [0, -1, 31, 1000])
def test_take_back_days_out_of_range_is_refused(bad):
    with pytest.raises(ValidationError):
        AssignIni(take_back_days=bad)


def test_take_back_days_edges_are_allowed():
    assert AssignIni(take_back_days=1).take_back_days == 1
    assert AssignIni(take_back_days=30).take_back_days == 30


# ---------- Take-back ----------
async def test_take_back_twice_in_a_row_does_nothing_the_second_time(client, take_back_3):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    async with AsyncSessionLocal() as db:
        first = await assign_service.take_back(db, await _at(3))
        await db.commit()
        second = await assign_service.take_back(db, await _at(3))
        await db.commit()
    assert first["taken_back"] == 2 and (second["taken_back"], second["warned"]) == (0, 0)


async def test_a_holiday_moves_the_take_back_day(client, take_back_3):
    await _setup(client, "a@kjsindia.com")
    day1, day3 = (await _at(1)), (await _at(3))  # worked out before the holiday exists
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
        db.add(Holiday(day=day1.date(), name="Test holiday"))
        await db.commit()
    today = local_day(datetime.now(timezone.utc))
    due = CalendarService.add_working_days(today, 3, {day1.date()})  # one working day later than before
    async with AsyncSessionLocal() as db:
        on_old_day = await assign_service.take_back(db, day3)
        await db.commit()
        later = await assign_service.take_back(db, _noon(due))
        await db.commit()
    assert on_old_day["taken_back"] == 0 and later["taken_back"] == 2


async def test_a_sunday_never_counts(client, monkeypatch):
    """Given on a Saturday with take_back_days=1: Sunday is not a working day, so nothing goes before Monday."""
    await _setup(client, "a@kjsindia.com")
    today = local_day(datetime.now(timezone.utc))
    saturday = today + timedelta(days=(5 - today.weekday()) % 7)
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
        for r in (await db.scalars(select(BuyerRecord).where(BuyerRecord.status == "assigned"))).all():
            r.assigned_at = _noon(saturday)
        await db.commit()
    monkeypatch.setenv("KJS__ASSIGN__TAKE_BACK_DAYS", "1")
    ini.reload_now()
    try:
        async with AsyncSessionLocal() as db:
            sunday = await assign_service.take_back(db, _noon(saturday + timedelta(days=1)))
            await db.commit()
            monday = await assign_service.take_back(db, _noon(saturday + timedelta(days=2)))
            await db.commit()
    finally:
        monkeypatch.undo()
        ini.reload_now()
    assert sunday["taken_back"] == 0 and monday["taken_back"] == 2


async def test_a_blank_outcome_still_counts_as_no_outcome(client, take_back_3):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
        for r in (await db.scalars(select(BuyerRecord))).all():
            r.outcome = "   "  # only spaces: nothing was written
        await db.commit()
        back = await assign_service.take_back(db, await _at(3))
        await db.commit()
    assert back["taken_back"] == 2


async def test_old_records_without_assigned_at_use_their_batch_date(client, take_back_3):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
        for r in (await db.scalars(select(BuyerRecord))).all():
            r.assigned_at = None  # as before migration 0049
        await db.commit()
        early = await assign_service.take_back(db, await _at(2))
        due = await assign_service.take_back(db, await _at(3))
        await db.commit()
    assert early["taken_back"] == 0 and due["taken_back"] == 2


async def test_a_batch_finished_in_full_is_never_touched(client, take_back_3):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    for rec in (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]:
        await client.patch(
            f"/api/v1/assign/records/{rec['id']}", json={"status": "done", "outcome": "ok"}, headers=HDR
        )
    async with AsyncSessionLocal() as db:
        back = await assign_service.take_back(db, await _at(10))
        await db.commit()
        batch = await db.scalar(select(Batch))
    assert (back["taken_back"], back["warned"]) == (0, 0) and batch.status == "done"


# ---------- Background jobs page ----------
async def _manager(client):
    await make_user("ops@kjsindia.com", permissions=["leads.view", "jobs.manage"])
    await login(client, "ops@kjsindia.com")


@pytest.mark.parametrize("name", ["AUTO_ASSIGN", "auto-assign", "a" * 61, "x;drop"])
async def test_bad_job_names_are_refused_before_anything_runs(client, name):
    await _manager(client)
    r = await client.put(f"/api/v1/admin/jobs/{name}", json={"enabled": False}, headers=HDR)
    assert r.status_code in (404, 422)


@pytest.mark.parametrize("body", [{}, {"enabled": "maybe"}, {"enabled": None}, {"on": True}])
async def test_switch_needs_a_real_yes_or_no(client, body):
    await _manager(client)
    r = await client.put("/api/v1/admin/jobs/auto_assign", json=body, headers=HDR)
    assert r.status_code == 422


async def test_switching_to_the_same_value_writes_no_audit_line(client):
    from app.models.audit import AuditLog

    await _manager(client)
    await client.put("/api/v1/admin/jobs/auto_assign", json={"enabled": True}, headers=HDR)  # already on
    async with AsyncSessionLocal() as db:
        n = len((await db.scalars(select(AuditLog).where(AuditLog.action == "job.switched"))).all())
    assert n == 0


async def test_logged_out_gets_401(client):
    r = await client.get("/api/v1/admin/jobs")
    assert r.status_code == 401
