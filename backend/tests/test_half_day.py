"""Half-day leave: ask, approve, then how the day counts in the week, month, roster and Excel."""

import io
from datetime import date

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.attendance import Regularization
from app.models.calendar import Holiday
from app.models.leave import LeaveRequest
from app.models.notification import Notification
from app.models.user import User
from app.services import attendance_service as att
from app.services import leave_service
from app.services.attendance import export, regularization
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.clock import ist

DAY = "2026-10-27"  # a Tuesday
D = date.fromisoformat(DAY)
LATER = ist("2026-10-30", "12:00")


async def _people() -> tuple[User, User]:
    await make_user("half@kjsindia.com")
    await make_user("boss@kjsindia.com", permissions=["attendance.manage", "leave.approve_hr"])
    async with AsyncSessionLocal() as db:
        me = await db.scalar(select(User).where(User.email == "half@kjsindia.com"))
        me.joined_on = date(2026, 1, 1)
        await db.commit()
        return me, await db.scalar(select(User).where(User.email == "boss@kjsindia.com"))


async def _leave(me: User, boss: User, approve: bool | None = True, half: bool = True) -> None:
    async with AsyncSessionLocal() as db:
        r = await leave_service.request_leave(
            db, await db.merge(me), "casual", D, D, "Doctor", half, "first_half" if half else None
        )
        if approve is not None:
            await leave_service.decide_leave(db, await db.merge(boss), r["id"], approve, "No cover")


async def _work(me: User) -> None:
    async with AsyncSessionLocal() as db:
        u = await db.merge(me)
        await att.check_in(db, u, now=ist(DAY, "14:00"))
        await att.check_out(db, u, now=ist(DAY, "18:00"))


async def _day(me: User, now=LATER) -> tuple:
    """(state, present, leave, absent) of DAY, the same in every view."""
    async with AsyncSessionLocal() as db:
        week = await att.week(db, me.id, D, now=now)
        month = await att.month(db, me.id, 2026, 10, now=now)
        roster = {r["user_id"]: r for r in await att.team_day(db, D)}
        book = load_workbook(await export.export_excel(db, D, D, user_id=me.id))
    state = week["days"][1]["state"]
    assert month["days"][26]["state"] == state
    if now is LATER:  # the roster and the Excel use today's real date
        assert roster[me.id]["state"] == state
        row = [c.value for c in book["Employee Summary"][2]]
        detail = [c.value for c in book["Detailed Attendance"][2]]
        assert detail[9] == state.replace("_", " ").title()
        return state, row[3], row[4], row[5]
    return state, None, None, None


async def test_half_day_then_working_the_other_half():
    me, boss = await _people()
    await _leave(me, boss)
    await _work(me)
    assert await _day(me) == ("half_day", 0.5, 0.5, 0)


async def test_half_day_and_never_came_is_half_absent():
    me, boss = await _people()
    await _leave(me, boss)
    assert await _day(me) == ("half_day", 0, 0.5, 0.5)


async def test_the_day_itself_is_not_absent_yet():
    me, boss = await _people()
    await _leave(me, boss)
    async with AsyncSessionLocal() as db:
        s = (await att.week(db, me.id, D, now=ist(DAY, "11:00")))["summary"]
    assert (s["present"], s["leave"], s["absent"]) == (0, 0.5, 1)  # 1 = Monday, with no check-in


async def test_approved_after_the_check_in():
    me, boss = await _people()
    await _work(me)
    await _leave(me, boss)
    assert await _day(me) == ("half_day", 0.5, 0.5, 0)


async def test_a_missed_punch_fix_keeps_the_half_day():
    me, boss = await _people()
    await _leave(me, boss)
    async with AsyncSessionLocal() as db:
        reg = Regularization(
            user_id=me.id,
            day=D,
            check_in_at=ist(DAY, "14:00"),
            check_out_at=ist(DAY, "18:00"),
            reason="forgot",
            status="pending",
        )
        db.add(reg)
        await db.commit()
        await regularization.decide(db, await db.merge(boss), reg.id, True)
    assert await _day(me) == ("half_day", 0.5, 0.5, 0)


@pytest.mark.parametrize("approve", [None, False])
async def test_waiting_or_rejected_changes_nothing(approve):
    me, boss = await _people()
    await _leave(me, boss, approve)
    await _work(me)
    assert await _day(me) == ("present", 1, 0, 0)


async def test_a_full_day_still_counts_as_one():
    me, boss = await _people()
    await _leave(me, boss, half=False)
    assert await _day(me) == ("leave", 0, 1, 0)


async def test_someone_elses_half_day_is_not_mine():
    me, boss = await _people()
    await _work(me)
    async with AsyncSessionLocal() as db:
        db.add(
            LeaveRequest(
                user_id=boss.id,
                leave_type="casual",
                start_date=D,
                end_date=D,
                is_half_day=True,
                half_day_session="first_half",
                reason="x",
                status="approved",
            )
        )
        await db.commit()
    assert await _day(me) == ("present", 1, 0, 0)


async def test_the_day_became_a_holiday():
    me, boss = await _people()
    await _leave(me, boss)
    async with AsyncSessionLocal() as db:
        db.add(Holiday(day=D, name="New holiday"))
        await db.commit()
    assert await _day(me) == ("holiday", 0, 0, 0)


async def test_excel_can_show_half_days_only():
    me, boss = await _people()
    await _leave(me, boss)
    async with AsyncSessionLocal() as db:
        f = await export.export_excel(db, date(2026, 10, 26), D, user_id=me.id, status_filter="half_day")
    rows = list(load_workbook(io.BytesIO(f.getvalue()))["Detailed Attendance"].values)
    assert len(rows) == 2 and rows[1][3] == DAY


async def test_what_the_form_sends_and_what_the_approver_sees(client):
    await _people()
    await login(client, "half@kjsindia.com")
    body = {
        "leave_type": "casual",
        "start_date": DAY,
        "end_date": DAY,
        "reason": "Doctor",
        "is_half_day": True,
        "half_day_session": "second_half",
    }
    r = await client.post("/api/v1/attendance/leaves", json=body, headers=HDR)
    assert r.status_code == 201 and r.json()["working_days"] == 0.5
    lid = r.json()["id"]
    # The employee can't approve it (not theirs to decide)
    no = await client.post(
        f"/api/v1/attendance/leaves/approvals/{lid}", json={"approve": True, "step": "hr"}, headers=HDR
    )
    assert no.status_code == 403
    await login(client, "boss@kjsindia.com")
    waiting = (await client.get("/api/v1/attendance/leaves/approvals", headers=HDR)).json()
    assert [x["half_day_session"] for x in waiting] == ["second_half"]
    async with AsyncSessionLocal() as db:
        title = await db.scalar(select(Notification.title).where(Notification.kind == "leave.request"))
    assert "(half day, second half)" in title


async def test_an_admin_may_still_approve_their_own(client):
    """For now (Vineet, 22 Dec); others can't."""
    for email, role, extra, want in (
        ("admin@kjsindia.com", "admin", [], 200),
        ("hr@kjsindia.com", "employee", ["attendance.manage", "leave.approve_hr"], 403),
    ):
        await signed_in(client, email, role=role, permissions=extra)
        body = {"leave_type": "casual", "start_date": DAY, "end_date": DAY, "reason": "Doctor"}
        body |= {"is_half_day": True, "half_day_session": "first_half"}
        lid = (await client.post("/api/v1/attendance/leaves", json=body, headers=HDR)).json()["id"]
        r = await client.post(
            f"/api/v1/attendance/leaves/approvals/{lid}", json={"approve": True, "step": "hr"}, headers=HDR
        )
        assert r.status_code == want
