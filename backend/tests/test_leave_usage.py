"""What leave does to the balance: reserved when asked for, taken at HR's yes, given back on a no or a cancel; too few
days never stop a request; new dates; holidays; and nothing before the go-live date."""

import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.core.clock import today_local
from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance
from app.models.leave import LeaveDay, LeaveRequest
from app.models.leave_ledger import LeaveLedger, LeavePolicy, LeaveSettings, LeaveType
from app.models.notification import Notification
from app.models.user import User
from app.services import calendar_service, leave_service
from app.services.auth_service import set_status
from tests.conftest import HDR, login, make_user
from tests.helpers.leave import (
    MON,
    A,
    D,
    ask,
    both_yes,
    credit,
    leave_body,
    left,
    live_since,
    send,
    team,
    type_id,
    uid,
)

AMY = "amy@kjsindia.com"


@pytest.fixture
async def ten(client):
    """Balances run, and amy has 10 casual days."""
    await team()
    await live_since()
    await credit(await uid(AMY), 10, "ten")


async def _sum(kind: str) -> float:
    async with AsyncSessionLocal() as db:
        return float(
            await db.scalar(
                select(func.coalesce(func.sum(LeaveLedger.days), 0)).where(LeaveLedger.kind == kind)
            )
        )


async def _days(leave: int) -> dict[str, float]:
    async with AsyncSessionLocal() as db:
        q = select(LeaveDay.how, func.sum(LeaveDay.days)).where(LeaveDay.request_id == leave)
        return {how: float(n) for how, n in (await db.execute(q.group_by(LeaveDay.how))).all()}


async def _status(leave: int) -> str:
    async with AsyncSessionLocal() as db:
        return (await db.get(LeaveRequest, leave)).status


async def _on_leave() -> list[date]:
    async with AsyncSessionLocal() as db:
        q = select(Attendance.day).where(Attendance.source == "leave").order_by(Attendance.day)
        return list((await db.scalars(q)).all())


async def _policy(**over) -> None:
    async with AsyncSessionLocal() as db:
        values = {
            "leave_type_id": await type_id(),
            "effective_from": today_local() - timedelta(days=30),
            "entitlement": D(12),
            "cycle_start_month": 1,
            "credit_every": "yearly",
            "timing": "upfront",
            "unused": "expire",
        }
        db.add(LeavePolicy(**values | over))
        await db.commit()


# ---------- Reserve, take, give back ----------
async def test_asking_reserves_and_hrs_yes_takes(client, ten):
    leave = await ask(client, days=3)
    assert await left() == 7 and await _sum("deduct") == 0
    r = await both_yes(client, leave)
    assert r.status_code == 200, r.text
    assert await left() == 7 and (await _sum("reserve"), await _sum("release"), await _sum("deduct")) == (
        -3,
        3,
        -3,
    )
    assert r.json()["split"] == {"paid": 3.0, "unpaid": 0.0, "advance": 0.0, "short": 0.0}


async def test_a_half_day_takes_half(client, ten):
    leave = await ask(client, is_half_day=True, half_day_session="first_half")
    assert await left() == 9.5
    await both_yes(client, leave)
    assert await left() == 9.5 and await _days(leave) == {"paid": 0.5}


async def test_sundays_and_holidays_inside_are_free(client, ten):
    async with AsyncSessionLocal() as db:
        hr = await db.get(User, await uid("hr@kjsindia.com"))
        await calendar_service.add_holiday(db, hr, MON + timedelta(days=1), "Festival")
    leave = await ask(client, days=8)  # Monday to Monday: 8 days, less the Sunday and the holiday
    assert await left() == 4 and await _days(leave) == {"paid": 6}


@pytest.mark.parametrize("step", ["manager", "hr"])
async def test_a_no_gives_the_days_back(client, ten, step):
    leave = await ask(client, days=2)
    if step == "hr":
        await send(client, "mia", f"/approvals/{leave}", {"approve": True, "step": "manager"})
    who = "mia" if step == "manager" else "hr"
    r = await send(
        client, who, f"/approvals/{leave}", {"approve": False, "step": step, "rejection_reason": "No cover"}
    )
    assert r.status_code == 200 and await left() == 10


# ---------- Too few days ----------
async def test_too_few_days_never_stop_it_and_hr_splits_the_rest(client, ten):
    await _policy(allow_advance=True)
    leave = await ask(client, days=13)  # Monday to Saturday week: 12 working days, 10 left
    assert await _days(leave) == {"paid": 10, "short": 2} and await left() == 0
    r = await both_yes(client, leave)
    assert r.status_code == 422 and r.json()["code"] == "split_needed" and r.json()["details"]["short"] == 2
    assert await _status(leave) == "pending" and await _sum("deduct") == 0  # nothing half done
    body = {"approve": True, "step": "hr"}
    for bad in ({"unpaid": 1}, {"unpaid": 2, "advance": 1}, {"unpaid": 3}):
        assert (await send(client, "hr", f"/approvals/{leave}", body | bad)).json()["code"] == "split_needed"
    assert (
        await send(client, "hr", f"/approvals/{leave}", body | {"unpaid": -1, "advance": 3})
    ).status_code == 422
    r = await send(client, "hr", f"/approvals/{leave}", body | {"unpaid": 1.5, "advance": 0.5})
    assert r.status_code == 200, r.text
    assert await _days(leave) == {"paid": 10, "advance": 0.5, "unpaid": 1.5} and await left() == -0.5
    await credit(await uid(AMY), 5, "next")  # the next credit fills the advance
    assert await left() == 4.5


async def test_hr_splits_what_is_short_now_not_when_it_was_asked(client, ten):
    leave = await ask(client, days=13)  # 12 working days, 10 left: 2 short
    await credit(await uid(AMY), 1, "one more")
    await send(client, "mia", f"/approvals/{leave}", {"approve": True, "step": "manager"})
    await login(client, "hr@kjsindia.com")
    row = (await client.get(f"{A}/leaves/approvals")).json()[0]
    assert row["split"] == {"paid": 11, "unpaid": 0, "advance": 0, "short": 1}
    assert await _days(leave) == {"paid": 10, "short": 2}  # looking saves nothing
    body = {"approve": True, "step": "hr", "unpaid": row["split"]["short"]}
    r = await send(client, "hr", f"/approvals/{leave}", body)
    assert r.status_code == 200, r.text
    assert r.json()["split"] == {"paid": 11, "unpaid": 1, "advance": 0, "short": 0}


async def test_a_mistyped_year_is_refused_before_anything_is_counted(client, ten):
    async def bad(path, first, last) -> str:
        body = leave_body(first) | {"end_date": last.isoformat()}
        r = await send(client, "amy", path, body)
        q = {"leave_type": "casual", "start_date": first.isoformat(), "end_date": last.isoformat()}
        check = await client.get("/api/v1/leave/check", params=q)
        assert r.status_code == check.status_code == 422 and r.json()["code"] == check.json()["code"]
        return r.json()["code"]

    leave = await ask(client)
    for path in ("", f"/{leave}/change"):
        assert await bad(path, MON, MON.replace(year=9999, day=28)) == "too_long"
        assert await bad(path, MON, MON + timedelta(days=366)) == "too_long"  # one day over
        assert await bad(path, date(9999, 12, 31), date(9999, 12, 31)) == "too_far"
        assert await bad(path, MON, MON - timedelta(days=1)) == "bad_dates"
    assert await _status(leave) == "pending"
    r = await send(client, "amy", f"/{leave}/change", leave_body(MON, 366))  # exactly the most
    assert r.status_code == 201, r.text


async def test_an_advance_only_where_the_policy_allows_it(client, ten):
    await _policy(allow_advance=False)
    leave = await ask(client, days=13)
    r = await both_yes(client, leave, advance=2)
    assert r.status_code == 422 and r.json()["code"] == "no_advance"
    assert await _status(leave) == "pending" and await _sum("deduct") == 0


async def test_with_no_balance_at_all_it_is_still_asked_and_approved(client):
    await team()
    await live_since()
    leave = await ask(client, days=2)
    assert await _days(leave) == {"short": 2}
    assert (await both_yes(client, leave, unpaid=2)).status_code == 200
    assert await left() == 0 and await _days(leave) == {"unpaid": 2}


async def test_unpaid_leave_touches_no_balance(client, ten):
    leave = await ask(client, days=2, leave_type="unpaid")
    assert (await both_yes(client, leave)).status_code == 200
    assert await left() == 10 and await _days(leave) == {"unpaid": 2}


async def test_only_credits_usable_on_the_day_pay_for_it(client):
    """Leave across a cycle end: old days pay until their last day, the new cycle's from their first."""
    await team()
    await live_since()
    amy = await uid(AMY)
    await credit(amy, 5, "old", ends=MON + timedelta(days=1))
    await credit(amy, 1, "new", on=MON + timedelta(days=2))
    leave = await ask(client, days=4)  # Mon, Tue: old. Wed: new. Thu: nothing left
    assert await _days(leave) == {"paid": 3, "short": 1}
    assert (await both_yes(client, leave, unpaid=1)).status_code == 200


async def test_two_requests_at_once_never_take_the_same_days(client):
    await team()
    await live_since()
    await credit(await uid(AMY), 1, "one")

    async def go(day):
        async with AsyncSessionLocal() as db:
            amy = await db.get(User, await uid(AMY))
            return (await leave_service.request_leave(db, amy, "casual", day, day, "Family"))["split"]

    got = await asyncio.gather(go(MON), go(MON + timedelta(days=1)))
    assert sorted(x["paid"] for x in got) == [0, 1] and await left() == 0


# ---------- Before the go-live date ----------
async def test_before_go_live_nothing_is_counted(client):
    await team()
    leave = await ask(client)  # no go-live date at all
    await live_since()  # it came while the request waited
    r = await both_yes(client, leave)
    assert r.status_code == 200 and "split" not in r.json() and await _days(leave) == {}
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(LeaveLedger)) == 0


async def test_only_the_days_from_go_live_on_are_counted(client, ten):
    start = MON - timedelta(days=21)  # a Monday in the past or today
    async with AsyncSessionLocal() as db:
        await db.merge(LeaveSettings(id=1, go_live=min(start + timedelta(days=2), today_local())))
        await db.commit()
        first = (await db.get(LeaveSettings, 1)).go_live
    leave = await ask(client, first - timedelta(days=1), 2)
    counted = sum((await _days(leave)).values())
    assert counted == (0 if first.weekday() == 6 else 1)


async def test_switched_off_still_counts(client, ten, monkeypatch):
    """The switch hides balances; it never loses days."""
    monkeypatch.setenv("KJS__MODULES__LEAVE", "off")
    ini.reload_now()
    try:
        leave = await ask(client, days=2)
        await both_yes(client, leave)
        assert await _sum("deduct") == -2
        await login(client, AMY)
        assert (await client.get("/api/v1/leave/balance")).status_code == 404
    finally:
        monkeypatch.undo()
        ini.reload_now()


# ---------- Cancelling ----------
async def test_cancelling_while_it_waits_is_at_once(client, ten):
    leave = await ask(client, days=2)
    assert (await send(client, "zed", f"/{leave}/cancel")).status_code == 404  # not theirs
    r = await send(client, "amy", f"/{leave}/cancel")
    assert r.json()["status"] == "cancelled" and await left() == 10
    assert (await send(client, "amy", f"/{leave}/cancel")).status_code == 409
    r = await send(client, "mia", f"/approvals/{leave}", {"approve": True, "step": "manager"})
    assert r.status_code == 409 and r.json()["code"] == "already_decided"
    async with AsyncSessionLocal() as db:
        q = select(Notification).where(Notification.kind == "leave.request", Notification.read_at.is_(None))
        assert (await db.scalars(q)).all() == []


async def test_approved_leave_is_cancelled_by_hr(client, ten):
    leave = await ask(client, days=2)
    await both_yes(client, leave)
    r = await send(client, "amy", f"/{leave}/cancel")
    assert (r.json()["status"], r.json()["cancel_asked"]) == ("approved", True)  # HR decides
    assert await left() == 8 and len(await _on_leave()) == 2
    assert (await send(client, "amy", f"/{leave}/cancel")).json()["code"] == "already_asked"
    body = {"approve": True, "reason": "Plans changed"}
    assert (await send(client, "mia", f"/approvals/{leave}/cancel", body)).status_code == 403
    await login(client, "hr@kjsindia.com")
    assert (await client.get("/api/v1/employee/updates", headers=HDR)).json()["leave_waiting"] == 1
    assert [x["id"] for x in (await client.get("/api/v1/attendance/leaves/approvals")).json()] == [leave]
    r = await send(client, "hr", f"/approvals/{leave}/cancel", body)
    assert r.json()["status"] == "cancelled" and await left() == 10 and await _on_leave() == []
    assert (await send(client, "hr", f"/approvals/{leave}/cancel", body)).status_code == 409  # a second click
    assert await left() == 10


async def test_hr_may_say_no_to_cancelling(client, ten):
    leave = await ask(client)
    await both_yes(client, leave)
    no = {"approve": False, "reason": "Already covered"}
    assert (await send(client, "hr", f"/approvals/{leave}/cancel", no)).status_code == 409  # nobody asked
    await send(client, "amy", f"/{leave}/cancel")
    r = await send(client, "hr", f"/approvals/{leave}/cancel", no)
    assert (r.json()["status"], r.json()["cancel_asked"]) == ("approved", False) and await left() == 9


async def test_cancelling_never_touches_a_day_with_a_punch(client, ten):
    leave = await ask(client, days=2)
    await both_yes(client, leave)
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(Attendance).where(Attendance.day == MON))
        row.check_in_at = datetime.now(timezone.utc)
        await db.commit()
    await send(client, "hr", f"/approvals/{leave}/cancel", {"approve": True, "reason": "Came in"})
    assert await _on_leave() == [MON]


# ---------- New dates ----------
async def test_new_dates_while_it_waits_replace_it_now(client, ten):
    leave = await ask(client, days=2)
    r = await send(client, "amy", f"/{leave}/change", leave_body(MON, 3))
    assert r.status_code == 201 and r.json()["stage"] == "manager"  # both approvals again
    assert await _status(leave) == "cancelled" and await left() == 7


async def test_new_dates_for_approved_leave_wait_for_both_approvals(client, ten):
    leave = await ask(client, days=2)
    await both_yes(client, leave)
    r = await send(client, "amy", f"/{leave}/change", leave_body(MON + timedelta(days=1), 3))
    assert r.status_code == 201, r.text  # it overlaps the old one: that is the point
    new = r.json()["id"]
    assert r.json()["replaces_id"] == leave and await _status(leave) == "approved"
    assert await left() == 7  # only the day on top is reserved
    again = await send(client, "amy", f"/{leave}/change", leave_body(MON + timedelta(days=7)))
    assert again.json()["code"] == "change_waiting"
    assert (await both_yes(client, new)).status_code == 200
    assert (await _status(leave), await _status(new)) == ("cancelled", "approved") and await left() == 7
    assert await _on_leave() == [MON + timedelta(days=n) for n in (1, 2, 3)]


async def test_new_dates_changed_again_still_replace_the_approved_leave(client, ten):
    leave = await ask(client, days=2)
    await both_yes(client, leave)
    first = (await send(client, "amy", f"/{leave}/change", leave_body(MON + timedelta(days=7), 2))).json()
    second = await send(client, "amy", f"/{first['id']}/change", leave_body(MON + timedelta(days=1), 2))
    assert second.status_code == 201, second.text  # it overlaps the approved leave: that is fine too
    new = second.json()
    assert new["replaces_id"] == leave and await _status(first["id"]) == "cancelled"
    assert await _status(leave) == "approved" and await left() == 8
    assert (await both_yes(client, new["id"])).status_code == 200
    assert await _status(leave) == "cancelled" and await left() == 8  # 2 days taken, not 4
    assert await _on_leave() == [MON + timedelta(days=n) for n in (1, 2)]


async def test_new_dates_refused_leave_the_old_leave_alone(client, ten):
    leave = await ask(client, days=2)
    await both_yes(client, leave)
    new = (await send(client, "amy", f"/{leave}/change", leave_body(MON, 4))).json()["id"]
    no = {"approve": False, "step": "manager", "rejection_reason": "No cover"}
    assert (await send(client, "mia", f"/approvals/{new}", no)).status_code == 200
    assert await _status(leave) == "approved" and await left() == 8 and len(await _on_leave()) == 2


async def test_new_dates_paid_by_another_credit_reserve_it(client):
    """The old dates used days that end before the new ones: those can't pay, so the others must be held."""
    await team()
    await live_since()
    amy = await uid(AMY)
    await credit(amy, 2, "ending", ends=MON + timedelta(days=5))
    await credit(amy, 2, "later")
    leave = await ask(client, days=2)
    await both_yes(client, leave)
    r = await send(client, "amy", f"/{leave}/change", leave_body(MON + timedelta(days=7), 2))
    assert r.status_code == 201, r.text
    assert r.json()["split"]["short"] == 0 and await _sum("reserve") == -4  # 2 when it was asked, 2 now
    assert await left() == 0  # nobody else's request can take them meanwhile
    assert (await both_yes(client, r.json()["id"])).status_code == 200


async def test_new_dates_with_all_days_used_need_no_split(client):
    """Moving 2 approved days with 0 left: the old days pay for the new ones."""
    await team()
    await live_since()
    await credit(await uid(AMY), 2, "two")
    leave = await ask(client, days=2)
    await both_yes(client, leave)
    r = await send(client, "amy", f"/{leave}/change", leave_body(MON + timedelta(days=7), 2))
    assert r.json()["split"]["short"] == 0 and await left() == 0
    assert (await both_yes(client, r.json()["id"])).status_code == 200 and await left() == 0


async def test_you_only_change_your_own(client, ten):
    leave = await ask(client)
    assert (await send(client, "zed", f"/{leave}/change", leave_body(MON))).status_code == 404
    assert await _status(leave) == "pending"


async def test_a_bad_change_keeps_the_waiting_request(client, ten):
    leave = await ask(client)
    sunday = MON + timedelta(days=6)
    r = await send(client, "amy", f"/{leave}/change", leave_body(sunday))
    assert r.json()["code"] == "no_working_days" and await _status(leave) == "pending" and await left() == 9


# ---------- Holidays ----------
async def test_a_holiday_added_later_gives_the_day_back(client, ten):
    leave = await ask(client, days=3)
    await both_yes(client, leave)
    async with AsyncSessionLocal() as db:
        hr = await db.get(User, await uid("hr@kjsindia.com"))
        h = await calendar_service.add_holiday(db, hr, MON + timedelta(days=1), "Festival")
    assert await left() == 8 and await _days(leave) == {"paid": 2}
    assert await _on_leave() == [MON, MON + timedelta(days=2)]
    async with AsyncSessionLocal() as db:
        hr = await db.get(User, await uid("hr@kjsindia.com"))
        await calendar_service.remove_holiday(db, hr, h.id)  # HR is told, nothing is taken by itself
        note = await db.scalar(
            select(Notification).where(Notification.user_id == hr.id, Notification.kind == "leave.holiday")
        )
    assert note and "amy" in note.body and await left() == 8
    assert await _on_leave() == [MON + timedelta(days=n) for n in range(3)]  # on leave again, not absent
    await send(client, "hr", f"/approvals/{leave}/cancel", {"approve": True, "reason": "Plans changed"})
    assert await left() == 10  # the day given back once is not given back again


async def test_a_holiday_added_while_it_waits_is_worked_out_at_hrs_yes(client, ten):
    leave = await ask(client, days=3)
    async with AsyncSessionLocal() as db:
        hr = await db.get(User, await uid("hr@kjsindia.com"))
        await calendar_service.add_holiday(db, hr, MON, "Festival")
    await both_yes(client, leave)
    assert await left() == 8 and await _days(leave) == {"paid": 2}


# ---------- People and types ----------
async def test_switching_someone_off_cancels_what_waits(client, ten):
    leave = await ask(client, days=2)
    await make_user("admin@kjsindia.com", role="admin")
    async with AsyncSessionLocal() as db:
        await set_status(db, await db.get(User, await uid("admin@kjsindia.com")), await uid(AMY), "disabled")
    assert await _status(leave) == "cancelled" and await left() == 10


async def _type(code="casual", **values):
    async with AsyncSessionLocal() as db:
        t = await db.scalar(select(LeaveType).where(LeaveType.code == code))
        for k, v in values.items():
            setattr(t, k, v)
        await db.commit()


async def test_a_type_archived_while_it_waits_is_still_decided(client, ten):
    leave = await ask(client)
    await _type(archived=True)
    assert (await both_yes(client, leave)).status_code == 200 and await left() == 9
    r = await send(client, "amy", "", leave_body(MON + timedelta(days=7)))
    assert r.status_code == 422 and r.json()["code"] == "bad_type"


@pytest.mark.parametrize(
    "rule, body, code",
    [
        ({}, {"leave_type": "made_up"}, "bad_type"),
        ({"departments": ["Sales"]}, {}, "type_not_for_you"),
        ({"min_service_months": 600}, {}, "type_not_for_you"),
        ({"half_day": False}, {"is_half_day": True, "half_day_session": "first_half"}, "no_half_day"),
    ],
)
async def test_the_types_own_rules(client, ten, rule, body, code):
    await _type(**rule)
    r = await send(client, "amy", "", leave_body(MON, **body))
    assert r.status_code == 422 and r.json()["code"] == code


# ---------- The form's check ----------
async def test_the_check_says_what_is_short_and_saves_nothing(client, ten):
    await login(client, AMY)
    q = {
        "leave_type": "casual",
        "start_date": MON.isoformat(),
        "end_date": (MON + timedelta(days=12)).isoformat(),
    }
    r = (await client.get("/api/v1/leave/check", params=q)).json()
    assert r == {"counted": True, "days": 12.0, "covered": 10.0, "short": 2.0}
    assert await left() == 10
    r = await client.get("/api/v1/leave/check", params=q | {"end_date": "2020-01-01"})
    assert r.status_code == 422
