"""Breaks: saved, closed when forgotten, and nobody can get stuck on one. Most tests try to break it on purpose."""

import asyncio
from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.models.attendance import Attendance
from app.models.audit import AuditLog
from app.models.breaks import Break
from app.models.shift import Shift
from app.models.user import User
from app.services import attendance_service as att
from app.services import break_service as br
from tests.conftest import HDR, login, make_user

DAY, NEXT = "2026-10-26", "2026-10-27"  # Monday, Tuesday
START, END = "/api/v1/attendance/break/start", "/api/v1/attendance/break/end"


def ist(d: str, hhmm: str) -> datetime:
    return att.to_utc(date.fromisoformat(d), hhmm)


async def _do(u: User, fn, d: str, hhmm: str, plus: int = 0):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(u), now=ist(d, hhmm) + timedelta(seconds=plus))


async def _refused(u: User, fn, d: str, hhmm: str, plus: int = 0) -> str:
    with pytest.raises(AppError) as e:
        await _do(u, fn, d, hhmm, plus)
    return e.value.code


async def _breaks(u: User) -> list[tuple]:
    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(select(Break).where(Break.user_id == u.id).order_by(Break.id))).all()
        return [(b.started_at, b.ended_at, b.end_source) for b in rows]


@pytest.fixture
def switch(monkeypatch):
    def set_(level: str):
        monkeypatch.setenv("KJS__MODULES__BREAKS", level)
        ini.reload_now()

    yield set_
    monkeypatch.undo()
    ini.reload_now()


# ---------- Normal use ----------
async def test_break_is_saved_and_hours_do_not_change():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    assert (await _do(u, att.today, DAY, "13:10"))["on_break_since"] == ist(DAY, "13:00").isoformat()
    await _do(u, br.end, DAY, "13:45")
    assert (await _do(u, att.today, DAY, "13:50"))["on_break_since"] is None
    await _do(u, att.check_out, DAY, "18:30")
    assert await _breaks(u) == [(ist(DAY, "13:00"), ist(DAY, "13:45"), "button")]
    assert (await _do(u, att.today, DAY, "18:31"))["hours"] == 9.0


async def test_two_breaks_in_one_day():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    for s, e in (("11:00", "11:15"), ("13:00", "13:45")):
        await _do(u, br.start, DAY, s)
        await _do(u, br.end, DAY, e)
    assert [b[2] for b in await _breaks(u)] == ["button", "button"]


async def test_each_start_and_end_is_audited():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "13:45")
    async with AsyncSessionLocal() as db:
        actions = (
            await db.scalars(
                select(AuditLog.action).where(AuditLog.action.like("attendance.break%")).order_by(AuditLog.id)
            )
        ).all()
    assert actions == ["attendance.break_start", "attendance.break_end"]


# ---------- Break it: wrong moment ----------
async def test_start_needs_a_check_in():
    u = await make_user("e@kjsindia.com")
    assert await _refused(u, br.start, DAY, "10:00") == "not_checked_in"
    await _do(u, att.check_in, DAY, "10:00")
    await _do(u, att.check_out, DAY, "11:00")
    assert await _refused(u, br.start, DAY, "11:30") == "not_checked_in"
    assert await _breaks(u) == []


async def test_start_on_leave_is_refused():
    u = await make_user("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        db.add(Attendance(user_id=u.id, day=date.fromisoformat(DAY), status="leave", source="leave"))
        await db.commit()
    assert await _refused(u, br.start, DAY, "10:00") == "not_checked_in"


async def test_second_start_and_end_without_a_break_are_refused():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    assert await _refused(u, br.end, DAY, "10:00") == "not_on_break"
    await _do(u, br.start, DAY, "13:00")
    assert await _refused(u, br.start, DAY, "13:05") == "already_on_break"
    assert len(await _breaks(u)) == 1


async def test_fast_clicks_wait_but_never_for_good():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    assert await _refused(u, br.end, DAY, "13:00", plus=1) == "too_soon"
    await _do(u, br.end, DAY, "13:00", plus=6)
    assert await _refused(u, br.start, DAY, "13:00", plus=7) == "too_soon"
    await _do(u, br.start, DAY, "13:00", plus=12)
    assert [b[2] for b in await _breaks(u)] == ["button", ""]


# ---------- Break it: two at once ----------
@pytest.mark.parametrize("n", range(3))
async def test_two_starts_at_once_save_one(n):
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    res = await asyncio.gather(*(_do(u, br.start, DAY, "13:00") for _ in range(4)), return_exceptions=True)
    assert sorted(getattr(r, "code", "ok") for r in res) == ["already_on_break"] * 3 + ["ok"]
    assert len(await _breaks(u)) == 1


async def test_two_ends_at_once_end_it_once():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    res = await asyncio.gather(*(_do(u, br.end, DAY, "13:45") for _ in range(4)), return_exceptions=True)
    assert sorted(getattr(r, "code", "ok") for r in res) == ["not_on_break"] * 3 + ["ok"]


@pytest.mark.parametrize("n", range(3))
async def test_check_out_and_end_at_once_never_fail_badly(n):
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    res = await asyncio.gather(
        _do(u, att.check_out, DAY, "13:45"), _do(u, br.end, DAY, "13:45"), return_exceptions=True
    )
    assert not isinstance(res[0], Exception)
    assert getattr(res[1], "code", "ok") in ("ok", "not_on_break")
    assert (await _breaks(u))[0][1] == ist(DAY, "13:45")


# ---------- Break it: forgotten ----------
async def test_check_out_ends_the_break():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "18:00")
    await _do(u, att.check_out, DAY, "18:20")
    assert await _breaks(u) == [(ist(DAY, "18:00"), ist(DAY, "18:20"), "check_out")]


async def test_next_check_in_ends_a_forgotten_break_at_the_auto_check_out_time():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, att.check_in, NEXT, "09:30")
    end = ist(DAY, "18:30") + timedelta(minutes=60)  # shift end + auto_out_grace_minutes
    assert await _breaks(u) == [(ist(DAY, "13:00"), end, "auto")]
    await _do(u, br.start, NEXT, "11:00")  # not blocked by yesterday's
    assert len(await _breaks(u)) == 2


async def test_a_break_started_after_the_auto_check_out_time_never_ends_before_it_started():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "21:00")
    await _do(u, att.check_in, NEXT, "09:30")
    assert await _breaks(u) == [(ist(DAY, "21:00"), ist(DAY, "21:00"), "auto")]


async def test_end_the_morning_after_is_possible_and_not_a_20_hour_break():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, NEXT, "09:00")
    assert await _breaks(u) == [(ist(DAY, "13:00"), ist(DAY, "18:30") + timedelta(minutes=60), "auto")]


# ---------- Break it: midnight ----------
async def test_break_across_midnight_on_a_night_shift():
    u = await make_user("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        s = Shift(name="Night", code="NGT", start_time=time(21, 0), end_time=time(5, 0), is_night_shift=True)
        db.add(s)
        await db.flush()
        (await db.get(User, u.id)).shift_id = s.id
        await db.commit()
    await _do(u, att.check_in, DAY, "21:00")
    await _do(u, br.start, DAY, "23:50")
    await _do(u, br.end, NEXT, "00:20")
    await _do(u, br.start, NEXT, "02:00")  # still the same shift
    await _do(u, att.check_out, NEXT, "02:30")
    assert await _breaks(u) == [
        (ist(DAY, "23:50"), ist(NEXT, "00:20"), "button"),
        (ist(NEXT, "02:00"), ist(NEXT, "02:30"), "check_out"),
    ]


async def test_a_check_in_forgotten_yesterday_does_not_count_as_checked_in():
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    assert await _refused(u, br.start, NEXT, "09:30") == "not_checked_in"


# ---------- Break it: people and switches ----------
async def test_logged_out_is_refused(client):
    for path in (START, END):
        assert (await client.post(path, headers=HDR)).status_code == 401


async def test_one_person_never_touches_another_persons_break(client):
    u = await make_user("e@kjsindia.com")
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, "13:00")
    await make_user("other@kjsindia.com")
    await login(client, "other@kjsindia.com")
    r = await client.post(END, headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "not_on_break"
    assert (await _breaks(u))[0][1] is None


async def test_switch_off_blocks_starting_but_never_ending(client, switch, monkeypatch):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    assert (await client.post("/api/v1/attendance/check-in", headers=HDR)).status_code == 200
    r = await client.post(START, headers=HDR)
    assert r.status_code == 200 and r.json()["on_break_since"]
    switch("off")
    r = await client.post(START, headers=HDR)
    assert r.status_code == 404 and r.json()["code"] == "module_off"
    async with AsyncSessionLocal() as db:  # past the click wait
        b = await db.scalar(select(Break))
        b.started_at -= timedelta(minutes=5)
        await db.commit()
    r = await client.post(END, headers=HDR)
    assert r.status_code == 200 and r.json()["on_break_since"] is None


async def test_admin_level_lets_only_admins_start(client, switch):
    switch("admin")
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    await client.post("/api/v1/attendance/check-in", headers=HDR)
    assert (await client.post(START, headers=HDR)).status_code == 404
    await make_user("a@kjsindia.com", role="admin")
    await login(client, "a@kjsindia.com")
    await client.post("/api/v1/attendance/check-in", headers=HDR)
    assert (await client.post(START, headers=HDR)).status_code == 200
