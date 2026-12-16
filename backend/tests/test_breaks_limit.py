"""The daily break limit (config/breaks.ini): breaks added up over a day, a new break refused once it is used, and a
break that runs past it plus the grace minutes ended by itself."""

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.models.breaks import Break
from app.models.notification import Notification
from app.models.user import User
from app.services import attendance_service as att
from app.services import break_service as br
from tests.conftest import make_user
from tests.helpers.breaks_monitoring import _kinds
from tests.helpers.clock import ist

DAY = "2026-10-26"  # a Monday


async def _user(email="e@kjsindia.com", **fields) -> User:
    await make_user(email)
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == email))
        for k, v in fields.items():
            setattr(u, k, v)
        await db.commit()
        await db.refresh(u)
        return u


async def _do(u: User, fn, hhmm: str):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(u), now=ist(DAY, hhmm))


async def _job(hhmm: str) -> dict:
    async with AsyncSessionLocal() as db:
        return await br.end_over_limit(db, now=ist(DAY, hhmm))


async def _breaks(u: User) -> list[tuple]:
    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(select(Break).where(Break.user_id == u.id).order_by(Break.id))).all()
        return [(b.started_at, b.ended_at, b.end_source) for b in rows]


async def _told() -> list[tuple[int, str]]:
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(Notification)
                .where(Notification.kind == "attendance.break_limit")
                .order_by(Notification.id)
            )
        ).all()
        return [(n.user_id, n.title) for n in rows]


@pytest.fixture
def limit(monkeypatch):
    def set_(minutes: int, grace: int = 5):
        monkeypatch.setenv("KJS__BREAKS__DAILY_LIMIT_MINUTES", str(minutes))
        monkeypatch.setenv("KJS__BREAKS__LIMIT_GRACE_MINUTES", str(grace))
        ini.reload_now()

    yield set_
    monkeypatch.undo()
    ini.reload_now()


async def test_one_long_break_ends_at_65_minutes_and_both_are_told():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _do(u, att.check_in, "09:30")
    await _do(u, br.start, "13:00")
    assert await _job("14:04") == {"ended": 0}
    assert await _job("14:05") == {"ended": 1}
    assert await _breaks(u) == [(ist(DAY, "13:00"), ist(DAY, "14:05"), "limit")]
    assert await _told() == [
        (u.id, "Your break was ended: 65 minutes of break today"),
        (boss.id, "e's break was ended after 65 minutes of break today"),
    ]
    assert await _job("14:10") == {"ended": 0}  # once


async def test_short_breaks_add_up_and_a_new_one_is_refused_once_the_hour_is_used():
    u = await _user()
    await _do(u, att.check_in, "09:30")
    for s, e in (("11:00", "11:20"), ("13:00", "13:30")):  # 50 minutes
        await _do(u, br.start, s)
        await _do(u, br.end, e)
    await _do(u, br.start, "16:00")  # 10 minutes left
    assert await _job("16:14") == {"ended": 0}
    assert await _job("16:15") == {"ended": 1}  # 50 + 15 = 65
    with pytest.raises(AppError) as e:
        await _do(u, br.start, "17:00")
    assert e.value.code == "break_limit_reached"
    assert e.value.message == "You have used all 60 minutes of break time today."


async def test_exactly_the_hour_used_refuses_a_new_break():
    u = await _user()
    await _do(u, att.check_in, "09:30")
    await _do(u, br.start, "13:00")
    await _do(u, br.end, "14:00")
    with pytest.raises(AppError) as e:
        await _do(u, br.start, "15:00")
    assert e.value.code == "break_limit_reached"


async def test_monitoring_starts_again_when_the_break_is_ended():
    u = await _user()
    await _do(u, att.check_in, "09:30")
    await _do(u, br.start, "13:00")
    await _job("14:05")
    assert (await _kinds(u))[-2:] == ["break_start", "break_end"]


async def test_check_out_first_leaves_nothing_to_end():
    u = await _user()
    await _do(u, att.check_in, "09:30")
    await _do(u, br.start, "13:00")
    await _do(u, att.check_out, "13:30")
    assert await _job("14:30") == {"ended": 0}
    assert [b[2] for b in await _breaks(u)] == ["check_out"]


async def test_the_limit_and_grace_come_from_breaks_ini(limit):
    limit(30, grace=0)
    u = await _user()
    await _do(u, att.check_in, "09:30")
    await _do(u, br.start, "13:00")
    assert await _job("13:29") == {"ended": 0}
    assert await _job("13:30") == {"ended": 1}


async def test_zero_means_no_limit(limit):
    limit(0)
    u = await _user()
    await _do(u, att.check_in, "09:30")
    await _do(u, br.start, "11:00")
    await _do(u, br.end, "13:00")
    await _do(u, br.start, "14:00")  # two hours used: still allowed
    assert await _job("16:00") == {"ended": 0}
