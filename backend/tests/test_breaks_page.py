"""Break minutes in the attendance views and the export, and reminders for a break nobody ended."""

import asyncio
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app.core.config import ini, ini_models
from app.core.database import AsyncSessionLocal
from app.jobs import runner
from app.models.attendance import Attendance
from app.models.breaks import Break
from app.models.notification import Notification
from app.models.user import User
from app.services import attendance_service as att
from app.services import break_service as br
from app.services.attendance import export as attendance_export
from tests.conftest import make_user
from tests.helpers.clock import ist

DAY, NEXT = "2026-10-26", "2026-10-27"


async def _user(email="e@kjsindia.com", role="employee", **fields) -> User:
    await make_user(email, role=role)
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == email))
        for k, v in fields.items():
            setattr(u, k, v)
        await db.commit()
        await db.refresh(u)
        return u


async def _do(u: User, fn, d: str, hhmm: str):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(u), now=ist(d, hhmm))


async def _on_break(u: User, at: str = "13:00"):
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, DAY, at)


async def _remind(d: str, hhmm: str) -> dict:
    async with AsyncSessionLocal() as db:
        return await br.remind(db, now=ist(d, hhmm))


async def _told() -> list[tuple[int, str]]:
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(Notification)
                .where(Notification.kind == "attendance.break_long")
                .order_by(Notification.id)
            )
        ).all()
        return [(n.user_id, n.title) for n in rows]


# ---------- Minutes ----------
async def test_minutes_in_week_month_and_export_and_hours_unchanged():
    u = await _user()
    await _on_break(u, "11:00")
    await _do(u, br.end, DAY, "11:15")
    await _do(u, br.start, DAY, "13:00")
    await _do(u, br.end, DAY, "13:45")
    await _do(u, att.check_out, DAY, "18:30")
    async with AsyncSessionLocal() as db:
        w = await att.week(db, u.id, date.fromisoformat(DAY), now=ist(DAY, "19:00"))
        m = await att.month(db, u.id, 2026, 10, now=ist(DAY, "19:00"))
        x = load_workbook(
            await attendance_export.export_excel(
                db, date.fromisoformat(DAY), date.fromisoformat(NEXT), user_id=u.id
            )
        )
    by_day = {str(d["day"]): d for d in w["days"]}
    assert (by_day[DAY]["break_minutes"], by_day[DAY]["hours"]) == (60, 9.0)
    assert by_day[NEXT]["break_minutes"] == 0
    md = {d["day"]: d for d in m["days"]}
    assert (md[DAY]["break_minutes"], md[DAY]["hours"], md[NEXT]["break_minutes"]) == (60, 9.0, 0)
    ws = x["Detailed Attendance"]
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0][-1] == "Break (min)" and rows[0][8:11] == (
        "Hours Worked",
        "Status",
        "Source",
    )  # old columns stay put
    assert (rows[1][8], rows[1][11]) == (9, 60) and rows[2][11] == "—"


async def test_an_open_break_counts_until_now_and_never_for_days():
    u = await _user()
    await _on_break(u)
    async with AsyncSessionLocal() as db:
        w = await att.week(db, u.id, date.fromisoformat(DAY), now=ist(DAY, "13:20"))
        assert w["days"][0]["break_minutes"] == 20
        w = await att.week(db, u.id, date.fromisoformat(DAY), now=ist("2026-10-31", "13:00"))
        assert (
            w["days"][0]["break_minutes"] == 6 * 60 + 30
        )  # until the auto check-out (19:30), like when it is closed


async def test_one_persons_minutes_never_show_for_another():
    u, other = await _user(), await _user("o@kjsindia.com")
    await _on_break(u)
    await _do(other, att.check_in, DAY, "09:30")
    async with AsyncSessionLocal() as db:
        w = await att.week(db, other.id, date.fromisoformat(DAY), now=ist(DAY, "14:00"))
    assert w["days"][0]["break_minutes"] == 0


# ---------- Reminders ----------
async def test_person_at_60_manager_at_90_once_each():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _on_break(u)
    assert await _remind(DAY, "13:59") == {"reminded": 0, "managers_told": 0}
    assert await _remind(DAY, "14:00") == {"reminded": 1, "managers_told": 0}
    assert await _remind(DAY, "14:05") == {"reminded": 0, "managers_told": 0}
    assert await _remind(DAY, "14:30") == {"reminded": 0, "managers_told": 1}
    assert await _remind(DAY, "15:30") == {"reminded": 0, "managers_told": 0}
    assert await _told() == [
        (u.id, "You have been on a break for 60 minutes"),
        (boss.id, "e has been on a break for 90 minutes"),
    ]


async def test_jobs_that_were_off_tell_both_at_once_but_once():
    boss = await _user("boss@kjsindia.com")
    u = await _user(reporting_to=boss.id)
    await _on_break(u)
    assert await _remind(DAY, "15:00") == {"reminded": 1, "managers_told": 1}


@pytest.mark.parametrize("boss_status", [None, "disabled"])
async def test_no_manager_tells_the_admins(boss_status):
    admin = await _user("a@kjsindia.com", role="admin")
    boss = await _user("boss@kjsindia.com", status=boss_status) if boss_status else None
    u = await _user(reporting_to=boss.id if boss else None)
    await _on_break(u)
    await _remind(DAY, "14:30")
    assert [uid for uid, _ in await _told()] == [u.id, admin.id]


async def test_an_admin_is_not_told_about_themselves():
    admin = await _user("a@kjsindia.com", role="admin")
    await _on_break(admin)
    assert await _remind(DAY, "14:30") == {"reminded": 1, "managers_told": 0}
    assert [uid for uid, _ in await _told()] == [admin.id]


async def test_ended_breaks_disabled_people_and_old_days_are_left_alone():
    u, gone, old = await _user(), await _user("g@kjsindia.com"), await _user("o@kjsindia.com")
    await _on_break(u)
    await _do(u, br.end, DAY, "13:30")
    await _on_break(gone)
    async with AsyncSessionLocal() as db:
        (await db.get(User, gone.id)).status = "disabled"
        await db.commit()
    await _on_break(old)
    assert await _remind(NEXT, "09:30") == {"reminded": 0, "managers_told": 0}
    async with AsyncSessionLocal() as db:
        (await db.scalar(select(Break).where(Break.user_id == old.id))).ended_at = ist(DAY, "13:05")
        await db.commit()
    assert await _remind(DAY, "15:00") == {"reminded": 0, "managers_told": 0}
    assert await _told() == []


async def test_two_jobs_at_once_remind_once():
    u = await _user()
    await _on_break(u)
    await asyncio.gather(*(_remind(DAY, "14:10") for _ in range(4)))
    assert [uid for uid, _ in await _told()] == [u.id]


async def test_the_next_break_is_reminded_again(monkeypatch):
    monkeypatch.setenv("KJS__BREAKS__DAILY_LIMIT_MINUTES", "0")  # 70 + 65 minutes: no limit here
    ini.reload_now()
    u = await _user()
    await _on_break(u, "11:00")
    await _remind(DAY, "12:05")
    await _do(u, br.end, DAY, "12:10")
    await _do(u, br.start, DAY, "14:00")
    await _remind(DAY, "15:05")
    assert len(await _told()) == 2


async def test_reminder_times_come_from_the_ini(monkeypatch):
    monkeypatch.setenv("KJS__BREAKS__REMIND_MINUTES", "20")
    monkeypatch.setenv("KJS__BREAKS__MANAGER_MINUTES", "15")  # a careless order still works
    ini.reload_now()
    await _user("a@kjsindia.com", role="admin")
    await _on_break(await _user())
    assert await _remind(DAY, "13:16") == {"reminded": 0, "managers_told": 1}
    assert await _remind(DAY, "13:21") == {"reminded": 1, "managers_told": 0}
    monkeypatch.undo()
    ini.reload_now()


async def test_the_job_runs_while_breaks_are_off(monkeypatch):
    monkeypatch.setenv("KJS__MODULES__BREAKS", "off")
    ini.reload_now()
    assert "break_reminders" in runner.JOBS and runner.should_run("break_reminders", working=False)
    monkeypatch.undo()
    ini.reload_now()


async def test_a_reminder_never_blocks_ending_the_break():
    u = await _user()
    await _on_break(u)
    res = await asyncio.wait_for(
        asyncio.gather(_remind(DAY, "14:10"), _do(u, br.end, DAY, "14:10"), return_exceptions=True), 20
    )
    assert not any(isinstance(r, Exception) for r in res), res
    async with AsyncSessionLocal() as db:
        assert (await db.scalar(select(Break.ended_at))) == ist(DAY, "14:10") + timedelta()


# ---------- Found by the code review ----------
async def test_review_an_export_with_more_rows_than_one_query_allows_does_not_crash():
    async with AsyncSessionLocal() as db:
        rows = [Attendance(id=i, user_id=1, day=date.fromisoformat(DAY)) for i in range(1, 40_001)]
        assert await br.minutes(db, rows) == {}


async def test_review_only_the_part_inside_a_corrected_day_counts_and_comes_back_when_corrected_again():
    u = await _user()
    await _on_break(u)
    await _do(u, br.end, DAY, "13:45")
    await _do(u, att.check_out, DAY, "18:30")

    async def minutes_with(check_in: str, check_out: str) -> int:
        async with AsyncSessionLocal() as db:
            row = await db.scalar(select(Attendance).where(Attendance.user_id == u.id))
            row.check_in_at, row.check_out_at = ist(DAY, check_in), ist(DAY, check_out)
            await db.commit()
            w = await att.week(db, u.id, date.fromisoformat(DAY), now=ist(DAY, "20:00"))
            return w["days"][0]["break_minutes"]

    assert await minutes_with("09:30", "13:20") == 20
    assert await minutes_with("09:30", "12:00") == 0
    assert await minutes_with("09:30", "18:30") == 45


async def test_review_nobody_is_told_to_open_a_page_they_cannot_see(monkeypatch):
    boss = await _user("boss@kjsindia.com")
    await _on_break(await _user(reporting_to=boss.id))
    for a in ("ATTENDANCE", "BATCHES", "MONITORING", "BREAKS", "MEETINGS", "PEOPLE", "LEAVE"):
        monkeypatch.setenv(f"KJS__MODULES__{a}", "admin")
    ini.reload_now()
    try:
        assert await _remind(DAY, "14:40") == {"reminded": 0, "managers_told": 0}
    finally:
        monkeypatch.undo()
        ini.reload_now()


@pytest.mark.parametrize("value", ["241", "480", "9", "0", "-1", "abc"])
def test_review_reminder_times_that_could_never_fire_are_refused(value):
    with pytest.raises(ValueError):
        ini_models.BreaksIni(manager_minutes=value)


async def test_review_a_long_export_counts_every_part(monkeypatch):
    monkeypatch.setattr(br, "IDS_PER_QUERY", 1)
    u, other = await _user(), await _user("o@kjsindia.com")
    for who in (u, other):
        await _on_break(who)
        await _do(who, br.end, DAY, "13:45")
    async with AsyncSessionLocal() as db:
        rows = list((await db.scalars(select(Attendance))).all())
        assert sorted((await br.minutes(db, rows, ist(DAY, "14:00"))).values()) == [45, 45]


async def test_review2_a_break_still_running_after_midnight_counts_until_now():
    u = await _user()
    await _do(u, att.check_in, DAY, "14:00")  # works late
    await _do(u, br.start, DAY, "23:30")
    async with AsyncSessionLocal() as db:
        w = await att.week(db, u.id, date.fromisoformat(DAY), now=ist(NEXT, "00:10"))
    assert w["days"][0]["break_minutes"] == 40


async def test_review2_nobody_is_told_to_end_a_break_the_page_no_longer_shows():
    u = await _user()
    await _do(u, att.check_in, DAY, "09:30")
    await _do(u, br.start, NEXT, "00:45")
    async with AsyncSessionLocal() as db:
        await br.monitoring_link_service.auto_out(db, now=ist(NEXT, "01:00"))
    assert (await _do(u, att.today, NEXT, "01:46"))["on_break_since"] is None  # the check-in is over 16 h old
    assert await _remind(NEXT, "01:46") == {"reminded": 0, "managers_told": 0}
