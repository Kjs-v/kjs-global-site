"""My breaks on one day (GET /attendance/breaks, the My activity page): right times, right day, only my own."""

from datetime import date, time, timedelta

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance
from app.models.shift import Shift
from app.models.user import User
from app.services import attendance_service as att
from app.services import break_service as br
from tests.conftest import HDR, make_user, signed_in
from tests.helpers.clock import ist

DAY, NEXT = "2026-10-26", "2026-10-27"  # Monday, Tuesday
URL = "/api/v1/attendance/breaks"


async def _do(u: User, fn, d: str, hhmm: str):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(u), now=ist(d, hhmm))


async def _seen(u: User, day: str, d: str, hhmm: str) -> tuple[list[tuple], int]:
    async with AsyncSessionLocal() as db:
        r = await br.my_day(db, u.id, date.fromisoformat(day), now=ist(d, hhmm))
    return [(b["started_at"], b["ended_at"], b["minutes"]) for b in r["breaks"]], r["total_minutes"]


def _at(d: str, hhmm: str) -> str:
    return ist(d, hhmm).isoformat()


async def test_no_attendance_and_no_breaks_are_empty():
    u = await make_user("e@kjsindia.com")
    assert await _seen(u, DAY, DAY, "10:00") == ([], 0)
    await _do(u, att.check_in, DAY, "09:30")
    assert await _seen(u, DAY, DAY, "10:00") == ([], 0)


async def test_two_breaks_oldest_first_and_the_same_total_as_the_attendance_page():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    for s, e in (("11:00", "11:15"), ("13:00", "13:30")):
        await _do(u, br.start, DAY, s)
        await _do(u, br.end, DAY, e)
    rows, total = await _seen(u, DAY, DAY, "14:00")
    assert rows == [
        (_at(DAY, "11:00"), _at(DAY, "11:15"), 15),
        (_at(DAY, "13:00"), _at(DAY, "13:30"), 30),
    ]
    async with AsyncSessionLocal() as db:
        week = await att.week(db, u.id, date.fromisoformat(DAY), now=ist(DAY, "14:00"))
    assert total == 45 == {str(d["day"]): d for d in week["days"]}[DAY]["break_minutes"]


async def test_only_the_running_break_has_no_end():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "11:00")
    await _do(u, br.end, DAY, "11:15")
    await _do(u, br.start, DAY, "13:00")
    assert await _seen(u, DAY, DAY, "13:00") == (
        [(_at(DAY, "11:00"), _at(DAY, "11:15"), 15), (_at(DAY, "13:00"), None, 0)],
        15,
    )
    assert (await _seen(u, DAY, DAY, "13:10"))[0][1] == (_at(DAY, "13:00"), None, 10)


async def test_a_break_forgotten_yesterday_is_not_still_running():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "18:00")
    end = (ist(DAY, "18:30") + timedelta(minutes=60)).isoformat()  # the auto check-out time
    assert await _seen(u, DAY, NEXT, "15:00") == ([(_at(DAY, "18:00"), end, 90)], 90)
    assert await _seen(u, NEXT, NEXT, "15:00") == ([], 0)


async def test_night_shift_break_after_midnight_is_on_the_check_in_day():
    u = await make_user("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        s = Shift(name="Night", code="NGT", start_time=time(21, 0), end_time=time(5, 0), is_night_shift=True)
        db.add(s)
        await db.flush()
        (await db.get(User, u.id)).shift_id = s.id
        await db.commit()
    await _do(u, att.check_in, DAY, "21:00")
    await _do(u, br.start, NEXT, "02:00")
    assert await _seen(u, DAY, NEXT, "02:10") == ([(_at(NEXT, "02:00"), None, 10)], 10)
    await _do(u, br.end, NEXT, "02:20")
    assert await _seen(u, DAY, NEXT, "02:30") == ([(_at(NEXT, "02:00"), _at(NEXT, "02:20"), 20)], 20)
    assert await _seen(u, NEXT, NEXT, "02:30") == ([], 0)


async def test_a_break_outside_the_corrected_times_is_left_out():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "17:00")
    await _do(u, br.end, DAY, "17:20")
    await _do(u, att.check_out, DAY, "18:30")
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(Attendance).where(Attendance.user_id == u.id))
        row.check_out_at = ist(DAY, "16:00")
        await db.commit()
    assert await _seen(u, DAY, DAY, "19:00") == ([], 0)


# ---------- Break it: people and switches ----------
async def test_logged_out_and_bad_days_are_refused(client):
    assert (await client.get(URL, params={"day": DAY})).status_code == 401
    await signed_in(client, "e@kjsindia.com")
    for params in ({}, {"day": "yesterday"}, {"day": "2026-02-30"}):
        assert (await client.get(URL, params=params)).status_code == 422


@pytest.mark.parametrize("role", ["employee", "admin"])
async def test_another_persons_breaks_never_appear(client, role):
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "13:20")
    await signed_in(client, "other@kjsindia.com", role=role)
    r = await client.get(URL, params={"day": DAY, "user_id": u.id})  # an id is ignored
    assert r.status_code == 200 and r.json() == {"breaks": [], "total_minutes": 0}


async def test_old_breaks_show_after_the_switch_is_off(client, monkeypatch):
    u = await signed_in(client, "e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "13:20")
    monkeypatch.setenv("KJS__MODULES__BREAKS", "off")
    ini.reload_now()
    try:
        assert (await client.post("/api/v1/attendance/break/start", headers=HDR)).status_code == 404
        r = await client.get(URL, params={"day": DAY})
        assert r.status_code == 200 and r.json()["total_minutes"] == 20
    finally:
        monkeypatch.undo()
        ini.reload_now()
