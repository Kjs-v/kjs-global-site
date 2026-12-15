"""Daily summary (mine.md, KJS Bot B3): morning plan and evening wrap-up, bell only, once a day each."""

from datetime import date

from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.calendar import Holiday
from app.models.leave import LeaveRequest
from app.models.notification import Notification
from app.models.ticket import Ticket
from app.models.user import User
from app.services import attendance_service as att
from app.services import daily_summary_service as ds
from tests.conftest import login, make_user
from tests.helpers.clock import ist
from tests.helpers.tickets_list import raise_, uid

FRI, SUN, MON = "2026-10-23", "2026-10-25", "2026-10-26"


async def _worker(email: str, **kw) -> User:
    u = await make_user(email, **kw)
    async with AsyncSessionLocal() as db:
        u = await db.merge(u)
        await att.check_in(db, u, now=ist(FRI, "09:30"))
        await att.check_out(db, u, now=ist(FRI, "18:30"))
    return u


async def _run(d: str, hhmm: str) -> dict:
    async with AsyncSessionLocal() as db:
        return await ds.daily_summary(db, now=ist(d, hhmm))


def _sent(out: dict) -> tuple[int, int]:
    return out["morning"], out["evening"]


async def _summary(email: str, kind: str) -> Notification | None:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Notification).where(Notification.user_id == await uid(email), Notification.kind == kind)
        )


async def test_morning_and_evening_once_each_in_their_window_bell_only():
    await _worker("e@kjsindia.com")
    assert _sent(await _run(MON, "09:00")) == (0, 0)  # too early
    assert (await _run(MON, "09:31"))["morning"] == 1
    assert (await _run(MON, "10:00"))["morning"] == 0  # once
    assert _sent(await _run(MON, "13:00")) == (0, 0)  # past the 3-hour window: no late "good morning"
    assert (await _run(MON, "18:31"))["evening"] == 1
    am = await _summary("e@kjsindia.com", "summary.morning")
    assert am.title == "Good morning: your day" and "Shift today: 09:30 to 18:30" in am.body
    assert am.email_status == "skipped"  # bell only
    pm = await _summary("e@kjsindia.com", "summary.evening")
    assert "Worked today: 0 h" in pm.body


async def test_not_on_sunday_a_holiday_or_for_someone_on_leave():
    await _worker("e@kjsindia.com")
    await _worker("off@kjsindia.com")
    assert (await _run(SUN, "09:31"))["morning"] == 0
    async with AsyncSessionLocal() as db:
        db.add(
            LeaveRequest(
                user_id=await uid("off@kjsindia.com"),
                leave_type="casual",
                start_date=date.fromisoformat(MON),
                end_date=date.fromisoformat(MON),
                reason="x",
                status="approved",
            )
        )
        await db.commit()
    assert (await _run(MON, "09:31"))["morning"] == 1  # e only
    assert await _summary("off@kjsindia.com", "summary.morning") is None
    async with AsyncSessionLocal() as db:
        db.add(Holiday(day=date(2026, 10, 27), name="Holiday"))
        await db.commit()
    assert (await _run("2026-10-27", "09:31"))["morning"] == 0


async def test_admins_get_the_team_part_and_people_who_never_punch_get_nothing():
    await _worker("e@kjsindia.com")
    await _worker("away@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    await make_user("never@kjsindia.com")
    async with AsyncSessionLocal() as db:
        for who, status in (("away@kjsindia.com", "approved"), ("e@kjsindia.com", "pending")):
            db.add(
                LeaveRequest(
                    user_id=await uid(who),
                    leave_type="casual",
                    start_date=date.fromisoformat(MON),
                    end_date=date.fromisoformat(MON),
                    reason="x",
                    status=status,
                )
            )
        await db.commit()
    assert (await _run(MON, "09:31"))["morning"] == 2  # e and the admin
    boss = (await _summary("boss@kjsindia.com", "summary.morning")).body
    assert "On leave today: away" in boss and "Leave requests waiting: 1" in boss
    assert (
        "On leave" not in (await _summary("e@kjsindia.com", "summary.morning")).body
    )  # team part: admins only
    assert await _summary("never@kjsindia.com", "summary.morning") is None
    assert (await _run(MON, "18:31"))["evening"] == 2
    assert "Didn't punch in today: e" in (await _summary("boss@kjsindia.com", "summary.evening")).body


async def test_tickets_due_tonight_and_missed_punch_outs_are_counted(client):
    u = await _worker("e@kjsindia.com")
    await make_user("raiser@kjsindia.com")
    async with AsyncSessionLocal() as db:  # Thursday: punched in, never out
        await att.check_in(db, await db.merge(u), now=ist("2026-10-22", "09:30"))
    await login(client, "raiser@kjsindia.com")
    t = await raise_(
        client, severity="Critical", assignee_ids=[await uid("e@kjsindia.com")]
    )  # resolve in 4 h
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, t["id"])).created_at = ist(MON, "08:00")  # due 12:00 Monday
        await db.commit()
    await _run(MON, "09:31")
    assert "Tickets due by tonight: 1" in (await _summary("e@kjsindia.com", "summary.morning")).body
    await _run(MON, "18:31")
    pm = (await _summary("e@kjsindia.com", "summary.evening")).body
    assert "Days this week with no punch-out: 1" in pm
    assert "Open tickets on you: 1 (1 late)" in pm


async def test_switched_off_or_moved(monkeypatch):
    await _worker("e@kjsindia.com")
    monkeypatch.setenv("KJS__REMINDERS__SUMMARY_MORNING_ON", "false")
    monkeypatch.setenv("KJS__REMINDERS__SUMMARY_EVENING_AT", "17:00")
    ini.reload_now()
    assert _sent(await _run(MON, "09:31")) == (0, 0)
    assert (await _run(MON, "17:05"))["evening"] == 1


def test_names_are_cut_after_ten():
    assert ds._names([f"p{i:02}" for i in range(12)]).endswith("p09 +2 more")


# ---------- Tried to break it ----------


async def test_someone_whose_shift_starts_later_is_not_called_absent():
    from datetime import time

    from app.models.shift import Shift

    await make_user("boss@kjsindia.com", role="admin")
    late = await _worker("late@kjsindia.com")
    night = await _worker("night@kjsindia.com")
    await _worker("day@kjsindia.com")
    async with AsyncSessionLocal() as db:
        s1 = Shift(name="Late", code="LATE", start_time=time(19, 0), end_time=time(23, 0))
        s2 = Shift(name="Night", code="NGT", start_time=time(21, 0), end_time=time(5, 0), is_night_shift=True)
        db.add_all([s1, s2])
        await db.flush()
        (await db.get(User, late.id)).shift_id = s1.id
        (await db.get(User, night.id)).shift_id = s2.id
        await db.commit()
    await _run(MON, "18:31")
    body = (await _summary("boss@kjsindia.com", "summary.evening")).body
    assert "Didn't punch in today: day" in body
    assert "late" not in body and "night" not in body


async def test_two_runs_at_once_send_one_summary_each():
    import asyncio

    await _worker("e@kjsindia.com")
    outs = await asyncio.gather(_run(MON, "09:31"), _run(MON, "09:31"))
    assert sum(o["morning"] for o in outs) == 1


async def test_a_bad_time_is_refused():
    import pytest
    from pydantic import ValidationError

    from app.core.config.ini_attendance import RemindersIni

    for bad in ("9:30", "24:00", "09.30", ""):
        with pytest.raises(ValidationError):
            RemindersIni(summary_morning_at=bad)


async def test_an_admin_on_leave_gets_nothing_and_a_disabled_person_neither():
    await make_user("boss@kjsindia.com", role="admin")
    gone = await _worker("gone@kjsindia.com")
    async with AsyncSessionLocal() as db:
        db.add(
            LeaveRequest(
                user_id=await uid("boss@kjsindia.com"),
                leave_type="casual",
                start_date=date.fromisoformat(MON),
                end_date=date.fromisoformat(MON),
                reason="x",
                status="approved",
            )
        )
        (await db.get(User, gone.id)).status = "disabled"
        await db.commit()
    assert (await _run(MON, "09:31"))["morning"] == 0


# ---------- Code review fixes (15 Dec) ----------


async def test_one_persons_failure_never_stops_the_others_and_is_not_retried_every_minute(monkeypatch):
    a = await _worker("a@kjsindia.com")
    await _worker("b@kjsindia.com")
    real, calls = ds._morning, []

    async def broken(db, u, *args):
        calls.append(u.id)
        if u.id == a.id:
            raise RuntimeError("bad data for a")
        return await real(db, u, *args)

    monkeypatch.setattr(ds, "_morning", broken)
    out = await _run(MON, "09:31")
    assert (out["morning"], out["failed"]) == (1, 1)
    assert await _summary("b@kjsindia.com", "summary.morning") is not None
    calls.clear()
    assert (await _run(MON, "09:32"))["failed"] == 0 and calls == []  # a is not tried again


async def test_no_deadlines_means_nothing_is_late_and_on_hold_is_not_counted(client):
    from tests.helpers.tickets_sla import settings

    u = await _worker("e@kjsindia.com")
    await make_user("raiser@kjsindia.com")
    await login(client, "raiser@kjsindia.com")
    held = await raise_(client, severity="Critical", assignee_ids=[u.id])
    async with AsyncSessionLocal() as db:
        t = await db.get(Ticket, held["id"])
        t.created_at = ist(MON, "08:00")
        t.sla_paused_at = ist(MON, "09:00")  # on hold: its clock isn't running
        await db.commit()
    await _run(MON, "09:31")
    assert "Tickets due" not in (await _summary("e@kjsindia.com", "summary.morning")).body
    await _run(MON, "18:31")
    assert "Open tickets on you: 1" in (pm := (await _summary("e@kjsindia.com", "summary.evening")).body)
    assert "late" not in pm
    # No resolve hours on any severity: still nothing "late"
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, held["id"])).sla_paused_at = None
        await db.commit()
    from app.services import ticket_settings_service

    async with AsyncSessionLocal() as db:
        sev = (await ticket_settings_service.get_settings(db))["severities"]
    await settings({"severities": [s | {"resolve_hours": None} for s in sev]})
    async with AsyncSessionLocal() as db:
        n, late = await ds._tickets(db, await db.get(User, u.id), ist(MON, "18:31"), None)
    assert (n, late) == (1, 0)


# ---------- Second review (15 Dec): nothing can stop everyone's summary ----------


async def test_a_broken_team_part_still_sends_everyones_summary(monkeypatch):
    await _worker("e@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")

    async def broken(*args):
        raise RuntimeError("bad shift data")

    monkeypatch.setattr(ds, "_team", broken)
    out = await _run(MON, "09:31")
    assert (out["morning"], out["failed"]) == (2, 0)  # both got theirs; the admin's just has no team lines
    assert await _summary("boss@kjsindia.com", "summary.morning") is not None


async def test_even_if_remembering_a_failure_fails_the_others_are_saved(monkeypatch):
    a = await _worker("a@kjsindia.com")
    await _worker("b@kjsindia.com")
    real_build, real_once = ds._morning, ds.sent_once
    failed_once = []

    async def broken_build(db, u, *args):
        if u.id == a.id:
            raise RuntimeError("bad data for a")
        return await real_build(db, u, *args)

    async def flaky_once(db, user_id, key):
        if user_id == a.id and failed_once:  # the second call for a: the "remember it failed" write
            raise RuntimeError("db hiccup")
        if user_id == a.id:
            failed_once.append(1)
        return await real_once(db, user_id, key)

    monkeypatch.setattr(ds, "_morning", broken_build)
    monkeypatch.setattr(ds, "sent_once", flaky_once)
    out = await _run(MON, "09:31")
    assert (out["morning"], out["failed"]) == (1, 1)
    assert await _summary("b@kjsindia.com", "summary.morning") is not None  # b's summary was still saved
