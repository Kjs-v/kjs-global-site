"""A holiday added or removed around approved leave: how the day counts, with leave balances off (no go-live date)."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance
from app.models.calendar import Holiday
from app.models.leave import LeaveRequest
from app.models.notification import Notification
from app.services import calendar_service, leave_service
from tests.test_half_day import D, _day, _leave, _people, _work


async def _add(boss, day: date = D) -> None:
    async with AsyncSessionLocal() as db:
        await calendar_service.add_holiday(db, await db.merge(boss), day, "Festival")


async def _remove(boss, day: date = D) -> None:
    async with AsyncSessionLocal() as db:
        h = await db.scalar(select(Holiday.id).where(Holiday.day == day))
        await calendar_service.remove_holiday(db, await db.merge(boss), h)


async def _rows(me) -> dict:
    async with AsyncSessionLocal() as db:
        q = select(Attendance).where(Attendance.user_id == me.id)
        return {r.day: (r.status, r.source) for r in await db.scalars(q)}


# ---------- Added, then removed ----------
@pytest.mark.parametrize("half, after", [(False, ("leave", 0, 1, 0)), (True, ("half_day", 0, 0.5, 0.5))])
async def test_leave_is_back_when_the_holiday_goes(half, after):
    me, boss = await _people()
    await _leave(me, boss, half=half)
    for _ in range(2):  # a second time changes nothing more
        await _add(boss)
        assert await _day(me) == ("holiday", 0, 0, 0)
        await _remove(boss)
        assert await _day(me) == after
    assert len(await _rows(me)) == 1
    async with AsyncSessionLocal() as db:
        q = select(Notification).where(Notification.user_id == boss.id, Notification.kind == "leave.holiday")
        assert len((await db.scalars(q)).all()) == 2  # HR is still told each time


async def test_leave_approved_while_it_was_a_holiday():
    """That day got no leave row at all when HR said yes."""
    me, boss = await _people()
    await _add(boss)
    async with AsyncSessionLocal() as db:
        r = await leave_service.request_leave(
            db, await db.merge(me), "casual", D, D + timedelta(days=1), "Doctor", False, None
        )
        await leave_service.decide_leave(db, await db.merge(boss), r["id"], True)
    assert list(await _rows(me)) == [D + timedelta(days=1)]
    await _remove(boss)
    assert await _day(me) == ("leave", 0, 1, 0)
    assert await _rows(me) == {D: ("leave", "leave"), D + timedelta(days=1): ("leave", "leave")}


@pytest.mark.parametrize("status", ["pending", "rejected", "cancelled"])
async def test_leave_that_is_not_approved_is_not_put_back(status):
    me, boss = await _people()
    await _leave(me, boss)
    await _add(boss)
    async with AsyncSessionLocal() as db:
        (await db.scalar(select(LeaveRequest))).status = status
        await db.commit()
    await _remove(boss)
    assert await _day(me) == ("absent", 0, 0, 1) and await _rows(me) == {}


async def test_only_the_people_on_leave_get_it():
    me, boss = await _people()
    await _leave(me, boss)
    await _add(boss)
    await _remove(boss)
    assert await _rows(boss) == {} and len(await _rows(me)) == 1


async def test_a_sunday_never_becomes_leave():
    me, boss = await _people()
    sunday = D + timedelta(days=5)
    async with AsyncSessionLocal() as db:
        r = await leave_service.request_leave(
            db, await db.merge(me), "casual", sunday - timedelta(days=1), sunday, "Doctor", False, None
        )
        await leave_service.decide_leave(db, await db.merge(boss), r["id"], True)
    await _add(boss, sunday)
    await _remove(boss, sunday)
    assert list(await _rows(me)) == [sunday - timedelta(days=1)]


# ---------- They came in ----------
async def test_working_on_a_holiday_takes_no_half_leave():
    me, boss = await _people()
    await _leave(me, boss)
    await _add(boss)
    await _work(me)
    assert await _day(me) == ("present", 1, 0, 0)
    await _remove(boss)  # a working day again: half leave, and the half they worked
    assert await _day(me) == ("half_day", 0.5, 0.5, 0)


async def test_the_day_they_worked_became_a_holiday_later():
    me, boss = await _people()
    await _leave(me, boss)
    await _work(me)
    assert await _day(me) == ("half_day", 0.5, 0.5, 0)
    await _add(boss)
    assert await _day(me) == ("present", 1, 0, 0)
