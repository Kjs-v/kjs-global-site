"""Reminders (mine.md, KJS Bot B4): not punched in, still punched in, ticket due soon. Each goes once.
The default shift (app.ini) is 09:30-18:30; reminders.ini: punch in +30 min, punch out +15 min, ticket -60 min."""

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select, update

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.calendar import Holiday
from app.models.leave import LeaveRequest
from app.models.notification import Notification
from app.models.sent_once import SentOnce
from app.models.shift import Shift
from app.models.ticket import Ticket
from app.models.user import User
from app.services import attendance_service as att
from app.services import reminder_service as rem
from tests.conftest import login, make_user
from tests.helpers.clock import ist
from tests.helpers.tickets_list import raise_, uid
from tests.helpers.tickets_sla import kinds

FRI, SUN, MON, TUE = "2026-10-23", "2026-10-25", "2026-10-26", "2026-10-27"
IN, OUT = "attendance.punch_in_reminder", "attendance.punch_out_reminder"


async def _user(email: str, **kw) -> User:
    """Someone who uses attendance: punched in and out last Friday."""
    u = await make_user(email, **kw)
    await _punch(u, att.check_in, FRI, "09:30")
    await _punch(u, att.check_out, FRI, "18:30")
    return u


async def _punch(u: User, fn, d: str, hhmm: str):
    async with AsyncSessionLocal() as db:
        await fn(db, await db.merge(u), now=ist(d, hhmm))


async def _run(d: str, hhmm: str) -> dict:
    async with AsyncSessionLocal() as db:
        return await rem.punch_reminders(db, now=ist(d, hhmm))


async def test_not_punched_in_is_reminded_once_after_30_minutes():
    u = await _user("e@kjsindia.com")
    await _user("early@kjsindia.com")
    await _punch(await _get("early@kjsindia.com"), att.check_in, MON, "09:35")
    assert (await _run(MON, "09:55"))["punch_in"] == 0  # not 30 minutes yet
    assert (await _run(MON, "10:05"))["punch_in"] == 1  # only the one who didn't come
    assert (await _run(MON, "11:00"))["punch_in"] == 0  # once a day
    assert await kinds(u.email) == [IN]
    assert await kinds("early@kjsindia.com") == []
    assert (await _run(TUE, "10:05"))["punch_in"] == 2  # a new day


async def test_no_punch_in_reminder_on_sunday_a_holiday_leave_or_after_the_shift():
    await _user("e@kjsindia.com")
    assert (await _run(SUN, "10:05"))["punch_in"] == 0
    async with AsyncSessionLocal() as db:
        db.add(Holiday(day=date.fromisoformat(MON), name="Diwali"))
        db.add(
            LeaveRequest(
                user_id=await uid("e@kjsindia.com"),
                leave_type="casual",
                start_date=date.fromisoformat(TUE),
                end_date=date.fromisoformat(TUE),
                reason="x",
                status="approved",
            )
        )
        await db.commit()
    assert (await _run(MON, "10:05"))["punch_in"] == 0
    assert (await _run(TUE, "10:05"))["punch_in"] == 0
    assert (await _run("2026-10-28", "19:00"))["punch_in"] == 0  # the shift is over: too late to help


async def test_people_who_never_punch_are_not_reminded():
    await make_user("never@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    assert (await _run(MON, "10:05"))["punch_in"] == 0


async def test_still_punched_in_is_reminded_once_15_minutes_after_the_shift():
    u = await _user("e@kjsindia.com")
    await _user("gone@kjsindia.com")
    await _punch(u, att.check_in, MON, "09:30")
    gone = await _get("gone@kjsindia.com")
    await _punch(gone, att.check_in, MON, "09:30")
    await _punch(gone, att.check_out, MON, "18:31")
    assert (await _run(MON, "18:40"))["punch_out"] == 0
    assert (await _run(MON, "18:50"))["punch_out"] == 1
    assert (await _run(MON, "20:00"))["punch_out"] == 0
    assert await kinds(u.email) == [OUT]
    assert await kinds(gone.email) == []


async def test_night_shift_belongs_to_the_day_it_started():
    u = await _user("night@kjsindia.com")
    async with AsyncSessionLocal() as db:
        s = Shift(name="Night", code="NGT", start_time=time(21, 0), end_time=time(5, 0), is_night_shift=True)
        db.add(s)
        await db.flush()
        (await db.get(User, u.id)).shift_id = s.id
        await db.commit()
    u = await _get(u.email)  # fresh: the old copy would put shift_id back to empty when merged
    await _punch(u, att.check_in, MON, "21:00")
    assert (await _run(TUE, "03:00"))["punch_out"] == 0  # in the middle of the shift
    assert (await _run(TUE, "05:20"))["punch_out"] == 1  # ended 05:00 + 15
    assert await kinds(u.email) == [OUT]


async def test_each_reminder_can_be_switched_off(monkeypatch):
    u = await _user("e@kjsindia.com")
    monkeypatch.setenv("KJS__REMINDERS__PUNCH_IN_ON", "false")
    monkeypatch.setenv("KJS__REMINDERS__PUNCH_OUT_MINUTES", "60")
    ini.reload_now()
    assert (await _run(MON, "10:05"))["punch_in"] == 0
    await _punch(u, att.check_in, MON, "10:10")
    assert (await _run(MON, "18:50"))["punch_out"] == 0  # 60 minutes now
    assert (await _run(MON, "19:31"))["punch_out"] == 1


async def test_a_reminder_is_saved_with_its_record_so_it_goes_once_even_twice_at_once():
    u = await _user("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        assert await rem.sent_once(db, u.id, "x") is True
        assert await rem.sent_once(db, u.id, "x") is False
        await db.commit()
    async with AsyncSessionLocal() as db:
        assert await rem.sent_once(db, u.id, "x") is False


async def test_old_records_are_deleted():
    u = await _user("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await rem.sent_once(db, u.id, "old")
        await rem.sent_once(db, u.id, "new")
        await db.commit()
        await db.execute(
            update(SentOnce)
            .where(SentOnce.key == "old")
            .values(created_at=datetime.now(timezone.utc) - timedelta(days=31))
        )
        await db.commit()
        assert (await rem.purge(db))["deleted"] == 1
        assert (await db.scalars(select(SentOnce.key))).all() == ["new"]


# ---------- Ticket due soon ----------


async def _ticket_age(tid: int, minutes: int) -> None:
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, tid)).created_at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        await db.commit()


async def _due() -> dict:
    async with AsyncSessionLocal() as db:
        return await rem.ticket_due_reminders(db)


async def test_assignees_hear_once_when_a_ticket_is_due_within_the_hour(client):
    for e in ("worker@kjsindia.com", "raiser@kjsindia.com"):
        await make_user(e)
    await login(client, "raiser@kjsindia.com")
    worker = await uid("worker@kjsindia.com")
    soon = await raise_(client, severity="Critical", assignee_ids=[worker])  # resolve in 4 h
    later = await raise_(client, severity="Critical", assignee_ids=[worker])
    late = await raise_(client, severity="Critical", assignee_ids=[worker])
    await _ticket_age(soon["id"], 3 * 60 + 20)  # 40 minutes left
    await _ticket_age(later["id"], 2 * 60)  # 2 hours left
    await _ticket_age(late["id"], 5 * 60)  # already late: escalation's job, not a reminder
    assert (await _due())["told"] == 1
    assert (await _due())["told"] == 0  # once per deadline
    assert (await kinds("worker@kjsindia.com")).count("ticket.due_soon") == 1
    assert "ticket.due_soon" not in await kinds("raiser@kjsindia.com")
    async with AsyncSessionLocal() as db:
        n = await db.scalar(select(Notification).where(Notification.kind == "ticket.due_soon"))
        assert "due in" in n.title and n.link.endswith(str(soon["id"]))


async def test_a_ticket_on_hold_or_with_reminders_off_is_not_reminded(client, monkeypatch):
    await make_user("worker@kjsindia.com")
    await make_user("raiser@kjsindia.com")
    await login(client, "raiser@kjsindia.com")
    t = await raise_(client, severity="Critical", assignee_ids=[await uid("worker@kjsindia.com")])
    await _ticket_age(t["id"], 3 * 60 + 20)
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).sla_paused_at = datetime.now(timezone.utc)
        await db.commit()
    assert (await _due())["told"] == 0
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).sla_paused_at = None
        await db.commit()
    monkeypatch.setenv("KJS__REMINDERS__TICKET_DUE_ON", "false")
    ini.reload_now()
    assert (await _due())["told"] == 0


async def _get(email: str) -> User:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User).where(User.email == email))


# ---------- Tried to break it ----------


async def test_two_runs_at_the_same_moment_send_one_reminder():
    import asyncio

    u = await _user("e@kjsindia.com")
    outs = await asyncio.gather(_run(MON, "10:05"), _run(MON, "10:05"))
    assert sum(o["punch_in"] for o in outs) == 1
    assert await kinds(u.email) == [IN]


async def test_a_deactivated_person_is_never_reminded():
    u = await _user("gone@kjsindia.com")
    async with AsyncSessionLocal() as db:
        (await db.get(User, u.id)).status = "disabled"
        await db.commit()
    assert (await _run(MON, "10:05"))["punch_in"] == 0


async def test_exact_edges_of_the_punch_in_window():
    await _user("e@kjsindia.com")
    assert (await _run(MON, "09:59"))["punch_in"] == 0
    assert (await _run(MON, "10:00"))["punch_in"] == 1  # start + 30 exactly: sent
    await _user("late@kjsindia.com")
    assert (await _run(MON, "18:30"))["punch_in"] == 0  # the shift has ended: too late to help


async def test_a_bad_minutes_value_is_refused():
    import pytest
    from pydantic import ValidationError

    from app.core.config.ini_attendance import RemindersIni

    for bad in (
        {"punch_in_minutes": 0},
        {"punch_out_minutes": 241},
        {"ticket_due_minutes": 5},
        {"keep_days": 1},
    ):
        with pytest.raises(ValidationError):
            RemindersIni(**bad)


async def test_someone_on_leave_who_came_in_anyway_still_gets_the_punch_out_reminder():
    u = await _user("e@kjsindia.com")
    async with AsyncSessionLocal() as db:
        db.add(
            LeaveRequest(
                user_id=u.id,
                leave_type="casual",
                start_date=date.fromisoformat(MON),
                end_date=date.fromisoformat(MON),
                reason="x",
                status="approved",
            )
        )
        await db.commit()
    await _punch(u, att.check_in, MON, "09:30")
    assert (await _run(MON, "18:50"))["punch_out"] == 1


# ---------- Code review fixes (15 Dec): punches by time, overtime, one failure ----------


async def _night(email: str) -> User:
    u = await _user(email)
    async with AsyncSessionLocal() as db:
        s = Shift(
            name="Night", code=f"N{u.id}", start_time=time(21, 0), end_time=time(5, 0), is_night_shift=True
        )
        db.add(s)
        await db.flush()
        (await db.get(User, u.id)).shift_id = s.id
        await db.commit()
    return await _get(email)


async def test_night_shift_check_in_after_midnight_counts_and_punch_out_is_reminded_on_time():
    u = await _night("night@kjsindia.com")
    await _punch(u, att.check_in, TUE, "00:30")  # filed under Tuesday, belongs to Monday's 21:00 shift
    assert (await _run(TUE, "01:00"))["punch_in"] == 0  # not "you haven't punched in"
    assert (await _run(TUE, "05:20"))[
        "punch_out"
    ] == 1  # forgot to punch out: reminded at once, not a day late
    assert await kinds(u.email) == [OUT]


async def test_overtime_after_the_shift_is_not_told_to_punch_out():
    u = await _user("e@kjsindia.com")
    await _punch(u, att.check_in, MON, "09:30")
    await _punch(u, att.check_out, MON, "18:30")
    await _punch(u, att.check_in, MON, "19:00")  # back for overtime, on purpose
    assert (await _run(MON, "19:01"))["punch_out"] == 0
    assert (await _run(MON, "20:00"))["punch_out"] == 0


async def test_coming_in_early_counts_for_the_shift():
    u = await _user("e@kjsindia.com")
    await _punch(u, att.check_in, MON, "07:00")  # 2.5 h early: inside the 3 h look-back
    assert (await _run(MON, "10:05"))["punch_in"] == 0


async def test_one_persons_failure_never_stops_the_others(monkeypatch):
    a = await _user("a@kjsindia.com")
    await _user("b@kjsindia.com")
    real = rem._remind

    async def broken(db, u, *args):
        if u.id == a.id:
            raise RuntimeError("bad data for a")
        return await real(db, u, *args)

    monkeypatch.setattr(rem, "_remind", broken)
    out = await _run(MON, "10:05")
    assert out["punch_in"] == 1 and out["failed"] == 1
    assert await kinds("b@kjsindia.com") == [IN]
