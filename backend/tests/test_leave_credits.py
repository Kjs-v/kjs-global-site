"""The leave run: what is due is given once and only from the go-live date on; late, double and failed runs; joining and
service dates; policy changes; carry-forward, ending and encashing days; the preview; special credits."""

import asyncio
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.core.clock import today_local
from app.core.database import AsyncSessionLocal
from app.models.leave_ledger import LeaveBalanceLock, LeaveLedger, LeavePolicy, LeaveSettings, LeaveType
from app.models.notification import Notification
from app.models.user import User
from app.services.auth_service import set_status
from app.services.leave import credits, ledger, schedule
from tests.conftest import HDR, login, make_user
from tests.helpers.leave import HR_KEYS, MON, D, ask, both_yes, credit, live_since, send, team, type_id, uid

L = "/api/v1/leave"
AMY = "amy@kjsindia.com"
LIVE = date(2027, 1, 1)


async def _live(day: date = LIVE) -> None:
    async with AsyncSessionLocal() as db:
        await db.merge(LeaveSettings(id=1, go_live=day))
        await db.commit()


async def _policy(entitlement=12, every="monthly", *, since=LIVE, **over) -> None:
    async with AsyncSessionLocal() as db:
        values = {"cycle_start_month": 1, "timing": "upfront", "prorate": True, "unused": "expire"} | over
        db.add(
            LeavePolicy(
                leave_type_id=await type_id(),
                effective_from=since,
                entitlement=D(entitlement),
                credit_every=every,
                **values,
            )
        )
        await db.commit()


async def _amy(joined: date | None = date(2020, 1, 1)) -> int:
    await make_user(AMY)
    async with AsyncSessionLocal() as db:
        u = await db.get(User, await uid(AMY))
        u.joined_on = joined
        await db.commit()
        return u.id


async def _run(day: date, **kw) -> dict:
    async with AsyncSessionLocal() as db:
        out = await credits.run(db, day, **kw)
        await db.commit()
        return out


async def _left(on: date, code="casual") -> float:
    async with AsyncSessionLocal() as db:
        return float(await ledger.available(db, await uid(AMY), await type_id(code), on))


async def _rows(kind="auto_credit") -> list[tuple[date, float, date | None]]:
    async with AsyncSessionLocal() as db:
        q = select(LeaveLedger).where(LeaveLedger.kind == kind).order_by(LeaveLedger.id)
        return [(r.effective_on, float(r.days), r.expires_on) for r in await db.scalars(q)]


# ---------- The schedule (no database) ----------
def _p(every, timing="upfront", days=12, start=1, months=()):
    return LeavePolicy(
        credit_every=every,
        timing=timing,
        entitlement=D(days),
        cycle_start_month=start,
        credit_months=list(months),
    )


@pytest.mark.parametrize("every", ["monthly", "quarterly", "half_yearly", "yearly"])
@pytest.mark.parametrize("days", [10, 12, 7, 18])
def test_the_periods_of_a_cycle_add_up_to_the_entitlement(every, days):
    p, day, total = _p(every, days=days, start=4), date(2026, 4, 1), D(0)
    while day <= date(2027, 3, 31):
        period = schedule.period_at(p, day)
        assert period.start == day and period.cycle_end == date(2027, 3, 31)
        total, day = total + period.days, period.end + timedelta(days=1)
    assert total == days and day == date(2027, 4, 1)


def test_custom_months_and_their_gaps():
    up, end = _p("custom", months=[3, 9]), _p("custom", "accrued", months=[3, 9])
    assert schedule.period_at(up, date(2026, 1, 9)).days == 0  # before the first credit
    assert schedule.period_at(up, date(2026, 12, 9)).start == date(2026, 9, 1)
    assert schedule.period_at(end, date(2026, 1, 9)).end == date(2026, 3, 31)
    assert schedule.period_at(end, date(2026, 12, 9)).days == 0  # after the last


# ---------- Once, and only what is due ----------
async def test_a_months_days_on_its_first_day_and_never_twice(client):
    await _amy()
    await _live()
    await _policy()
    assert (await _run(LIVE))["credits"] == 1
    assert (await _run(LIVE))["credits"] == 0
    assert (await _run(date(2027, 1, 31)))["credits"] == 0
    assert (await _run(date(2027, 2, 1)))["credits"] == 1
    end = date(2027, 12, 31)
    assert await _rows() == [(LIVE, 1, end), (date(2027, 2, 1), 1, end)]


async def test_two_runs_at_once_give_once(client):
    await _amy()
    await _live()
    await _policy()
    await asyncio.gather(_run(LIVE), _run(LIVE), _run(LIVE))
    assert len(await _rows()) == 1


async def test_a_run_that_was_missed_catches_up(client):
    await _amy()
    await _live()
    await _policy()
    assert (await _run(date(2027, 4, 15)))["credits"] == 4
    assert [d for d, _, _ in await _rows()] == [date(2027, m, 1) for m in (1, 2, 3, 4)]


async def test_accrued_days_come_at_the_end_of_the_month(client):
    await _amy()
    await _live()
    await _policy(timing="accrued")
    assert (await _run(date(2027, 1, 30)))["credits"] == 0
    assert (await _run(date(2027, 1, 31)))["credits"] == 1


async def test_nothing_before_go_live_and_only_a_share_of_the_year_from_then_on(client):
    await _amy()
    await _live(date(2027, 7, 1))
    await _policy(every="yearly", since=date(2026, 1, 1), prorate=False)
    assert "skipped" in await _run(date(2027, 6, 30))
    await _run(date(2027, 7, 1))
    assert await _rows() == [(date(2027, 7, 1), 6.05, date(2027, 12, 31))]  # 184 of 365 days of 12


async def test_nothing_without_a_policy_for_an_unpaid_or_an_archived_type(client):
    await _amy()
    await _live()
    assert (await _run(LIVE))["credits"] == 0
    await _policy()
    async with AsyncSessionLocal() as db:
        (await db.get(LeaveType, await type_id())).archived = True
        await db.commit()
    assert (await _run(LIVE))["credits"] == 0


# ---------- Joining, service, being switched off ----------
@pytest.mark.parametrize("prorate, days", [(True, 0.55), (False, 1)])
async def test_someone_who_joins_in_the_middle_of_a_month(client, prorate, days):
    await _amy(joined=date(2027, 3, 15))
    await _live()
    await _policy(prorate=prorate)
    assert (await _run(date(2027, 3, 14)))["credits"] == 0
    await _run(date(2027, 3, 15))
    assert await _rows() == [(date(2027, 3, 15), days, date(2027, 12, 31))]  # 17 of 31 days


async def test_days_start_after_the_months_of_service(client):
    await _amy(joined=date(2026, 11, 1))
    await _live()
    await _policy()
    async with AsyncSessionLocal() as db:
        (await db.get(LeaveType, await type_id())).min_service_months = 6
        await db.commit()
    assert (await _run(date(2027, 4, 30)))["credits"] == 0
    assert (await _run(date(2027, 5, 1)))["credits"] == 1


async def _off(day: date) -> None:
    async with AsyncSessionLocal() as db:
        amy = await db.get(User, await uid(AMY))
        await credits.switched_off(db, amy, day)
        amy.status = "disabled"
        await db.commit()


async def _on(day: date) -> None:
    async with AsyncSessionLocal() as db:
        amy = await db.get(User, await uid(AMY))
        amy.status = "active"
        await credits.back_again(db, amy.id, day)
        await db.commit()


async def test_nothing_for_the_time_someone_was_switched_off(client):
    await _amy()
    await _live()
    await _policy()
    await _off(date(2027, 2, 10))
    await _run(date(2027, 5, 1))
    assert [d for d, _, _ in await _rows()] == [LIVE, date(2027, 2, 1)]  # January and February were theirs
    await _on(date(2027, 5, 16))
    await _run(date(2027, 6, 1))
    assert (await _rows())[2:] == [
        (date(2027, 5, 16), 0.52, date(2027, 12, 31)),  # 16 of 31 days, and nothing for March and April
        (date(2027, 6, 1), 1, date(2027, 12, 31)),
    ]


async def test_days_earned_before_being_switched_off_are_kept(client):
    """Yearly days given at the year's end: off and on again in the middle must not lose the first half."""
    await _amy()
    await _live()
    await _policy(12, "yearly", timing="accrued", unused="carry")
    await _off(date(2027, 6, 30))
    assert await _rows() == [(date(2027, 6, 30), 5.95, None)]  # 181 of 365 days
    await _on(date(2027, 6, 30))  # a mistake: on again the same day
    await _off(date(2027, 6, 30))
    await _on(date(2027, 6, 30))
    assert (await _run(date(2027, 12, 30)))["credits"] == 0
    await _run(date(2027, 12, 31))
    assert [n for _, n, _ in await _rows()] == [5.95, 6.05]


async def test_switching_an_account_off_and_on_through_the_portal(client):
    amy = await _amy()
    today = today_local()
    await _live(today - timedelta(days=40))
    await _policy(12, "yearly", since=date(2020, 1, 1), timing="accrued", unused="carry")
    await make_user("admin@kjsindia.com", role="admin")
    for status in ("disabled", "active"):
        async with AsyncSessionLocal() as db:
            await set_status(db, await db.get(User, await uid("admin@kjsindia.com")), amy, status)
    got = await _rows()
    assert len(got) >= 1 and all(d <= today for d, _, _ in got) and sum(n for _, n, _ in got) > 1


# ---------- A type for some departments ----------
async def _department(name: str) -> None:
    async with AsyncSessionLocal() as db:
        (await db.get(User, await uid(AMY))).branch = name
        await db.commit()


async def test_moving_into_a_department_gives_nothing_for_the_months_before(client):
    await _amy()
    await _live()
    await _policy()
    async with AsyncSessionLocal() as db:
        (await db.get(LeaveType, await type_id())).departments = ["Sales"]
        await db.commit()
    for day in (LIVE, date(2027, 3, 31)):
        assert (await _run(day))["credits"] == 0
    await _department("Sales")
    await _run(date(2027, 4, 1))
    assert await _rows() == [(date(2027, 4, 1), 1, date(2027, 12, 31))]
    # Out again, and back in July: April stays, May and June are not theirs
    await _department("Accounts")
    for day in (date(2027, 4, 2), date(2027, 6, 30)):
        assert (await _run(day))["credits"] == 0
    await _department("Sales")
    await _run(date(2027, 7, 1))
    assert [d for d, _, _ in await _rows()] == [date(2027, 4, 1), date(2027, 7, 1)]


async def test_leaving_a_department_keeps_what_was_earned_once(client):
    """Given at the year's end, so nothing was given yet when they leave."""
    await _amy()
    await _department("Sales")
    await _live()
    await _policy(12, "yearly", timing="accrued", unused="carry")
    async with AsyncSessionLocal() as db:
        (await db.get(LeaveType, await type_id())).departments = ["Sales"]
        await db.commit()
    assert (await _run(date(2027, 6, 29)))["credits"] == 0
    await _department("Accounts")
    for day in (date(2027, 7, 1), date(2027, 9, 1)):
        await _run(day)
    assert await _rows() == [(date(2027, 6, 30), 5.95, None)]


# ---------- A policy that changes ----------
async def test_a_new_policy_starts_with_the_next_period(client):
    await _amy()
    await _live()
    await _policy(12)
    await _policy(24, since=date(2027, 3, 10))
    await _run(date(2027, 4, 1))
    assert [n for _, n, _ in await _rows()] == [1, 1, 1, 2]  # March was given before the change


async def test_from_a_whole_year_to_months_gives_nothing_twice(client):
    await _amy()
    await _live()
    await _policy(12, "yearly")
    await _run(LIVE)
    await _policy(12, "monthly", since=date(2027, 6, 1))
    assert (await _run(date(2027, 12, 31)))["credits"] == 0
    assert (await _run(date(2028, 1, 1)))["credits"] == 1


async def test_from_months_to_a_whole_year_gives_only_the_rest(client):
    await _amy()
    await _live()
    await _policy(12, "monthly")
    await _run(date(2027, 6, 1))
    await _policy(12, "yearly", since=date(2027, 6, 15))
    await _run(date(2027, 7, 1))
    assert (await _rows())[-1][:2] == (date(2027, 7, 1), 6.05)


# ---------- The end of a cycle ----------
async def test_unused_days_end(client):
    await _amy()
    await _live()
    await _policy(12, "yearly")
    await _run(LIVE)
    assert await _left(date(2027, 12, 31)) == 12
    await _run(date(2028, 1, 1))
    assert await _rows("expiry") == [(date(2027, 12, 31), -12, None)]
    assert await _left(date(2028, 1, 1)) == 12  # only the new year's
    await _run(date(2028, 1, 2))
    assert len(await _rows("expiry")) == 1


async def test_unused_days_are_encashed(client):
    await _amy()
    await _live()
    await _policy(12, "yearly", unused="encash")
    await _run(LIVE)
    await _run(date(2028, 1, 1))
    assert await _rows("encashment") == [(date(2027, 12, 31), -12, None)] and await _rows("expiry") == []


async def test_carried_days_stop_at_the_limit(client):
    await _amy()
    await _live()
    await _policy(12, "yearly", unused="carry", carry_limit=D(5))
    await _run(LIVE)
    for day in (date(2028, 1, 1), date(2028, 1, 1), date(2028, 3, 1)):
        await _run(day)
        assert await _left(day) == 17
    assert await _rows("expiry") == [(date(2027, 12, 31), -7, None)]


async def test_carried_days_can_end_on_their_own_day(client):
    await _amy()
    await _live()
    await _policy(12, "yearly", unused="carry", carry_limit=D(5), carry_expires_months=3)
    await _run(LIVE)
    await _run(date(2028, 1, 1))
    assert await _left(date(2028, 3, 31)) == 17 and await _left(date(2028, 4, 1)) == 12
    await _run(date(2028, 4, 1))
    assert await _left(date(2028, 4, 1)) == 12


async def test_a_run_that_missed_the_new_year_still_carries_right(client):
    """Monthly days, nothing ran from October on: the old year's last days count towards its limit."""
    await _amy()
    await _live()
    await _policy(12, "monthly", unused="carry", carry_limit=D(5))
    await _run(date(2027, 9, 1))
    await _run(date(2028, 2, 1))
    assert await _left(date(2028, 2, 1)) == 7  # 5 carried, January and February


# ---------- An advance is paid back ----------
async def test_the_next_credit_pays_an_advance_back_and_a_cancel_returns_it(client):
    await team()
    start = await live_since()
    await _policy(12, "yearly", since=start, allow_advance=True)
    leave = await ask(client, days=2)
    assert (await both_yes(client, leave, advance=2)).status_code == 200
    amy, casual = await uid(AMY), await type_id()

    async def give(days, key):
        async with AsyncSessionLocal() as db:
            await ledger.lock(db, amy, casual)
            row = {"user_id": amy, "type_id": casual, "effective_on": today_local(), "key": key}
            await ledger.give(db, **row, kind="manual_credit", days=D(days))
            await db.commit()
            return float(await ledger.available(db, amy, casual))

    assert await give("0.5", "a") == -1.5
    assert await give("0.5", "a") == -1.5  # the same credit again
    assert await give("3", "b") == 1.5
    await send(client, "hr", f"/approvals/{leave}/cancel", {"approve": True, "reason": "Plans changed"})
    async with AsyncSessionLocal() as db:
        assert await ledger.available(db, amy, casual) == D("3.5")  # nothing lost, nothing twice


# ---------- Failures ----------
async def test_one_failure_stops_nobody_and_is_tried_again(client, monkeypatch):
    await _amy()
    bob = await make_user("bob@kjsindia.com")
    await _live()
    await _policy()
    real, broken = credits._give_due, {await uid(AMY)}

    async def sometimes(db, user, *a):
        given = await real(db, user, *a)
        if user.id in broken:
            raise RuntimeError("broken")  # after the credit was written: it must not stay
        return given

    monkeypatch.setattr(credits, "_give_due", sometimes)

    async def tick():
        async with AsyncSessionLocal() as db:
            out = await credits.leave_credits(db, LIVE)
            await db.commit()
            return out

    out = await tick()
    assert [f["name"] for f in out["failed"]] == ["amy"] and len(await _rows()) >= 1
    async with AsyncSessionLocal() as db:
        assert await ledger.available(db, bob.id, await type_id(), LIVE) == 1
    assert await _left(LIVE) == 0
    broken.clear()
    assert (await tick())["failed"] == [] and await _left(LIVE) == 1
    assert await tick() == {"skipped": "done today"}


# ---------- Preview, by hand, special credits ----------
async def _hr(client, *perms):
    await make_user("hr@kjsindia.com", permissions=["leads.view", *(perms or HR_KEYS)])
    await login(client, "hr@kjsindia.com")


async def test_the_preview_saves_nothing(client):
    await _amy(joined=None)
    await _hr(client)
    assert (await client.get(f"{L}/runs/preview")).json()["code"] == "no_go_live"
    start = today_local() + timedelta(days=10)
    await _live(start)
    await _policy(since=start.replace(day=1))
    r = (await client.get(f"{L}/runs/preview")).json()
    assert r["day"] == start.isoformat() and {x["name"] for x in r["rows"]} >= {"amy", "hr"}
    assert "amy" in r["no_joining_date"] and "Casual leave" not in r["no_policy"] and r["no_policy"]
    async with AsyncSessionLocal() as db:
        for table in (LeaveLedger, LeaveBalanceLock):
            assert await db.scalar(select(func.count()).select_from(table)) == 0
    assert (await client.post(f"{L}/runs", headers=HDR)).json()["code"] == "not_live"


@pytest.mark.parametrize(
    "perms, code", [(["leave.approve_hr"], 403), (["leave.adjust"], 403), (["leave.manage"], 200)]
)
async def test_who_may_run_and_preview(client, perms, code):
    await _live(today_local())
    await _hr(client, *perms)
    assert (await client.get(f"{L}/runs/preview")).status_code == code
    assert (await client.post(f"{L}/runs", headers=HDR)).status_code == code
    assert (await client.get(f"{L}/runs/last")).status_code == 200


async def test_a_special_credit_reaches_each_person_once(client):
    amy = await _amy()
    await live_since()
    await _hr(client)
    body = {
        "type_id": await type_id(),
        "days": 1,
        "effective_on": today_local().isoformat(),
        "reason": "Company anniversary",
        "key": "anniversary-1",
    }
    r = await client.post(f"{L}/grants", json=body, headers=HDR)
    assert r.status_code == 200 and r.json()["people"] == 1  # not HR's own
    await client.post(f"{L}/grants", json=body, headers=HDR)  # the second click
    async with AsyncSessionLocal() as db:
        assert await ledger.available(db, amy, body["type_id"]) == 1
    r = await client.post(f"{L}/grants", json=body | {"departments": ["Nowhere"]}, headers=HDR)
    assert r.json()["code"] == "nobody"
    await login(client, AMY)
    assert (await client.post(f"{L}/grants", json=body, headers=HDR)).status_code == 403


async def test_people_are_told_once_that_days_end(client):
    amy = await _amy()
    await live_since()
    await _policy(since=today_local() + timedelta(days=400))  # the type is in use, nothing is due
    await credit(amy, 3, "ending", ends=today_local() + timedelta(days=10))
    await credit(amy, 3, "later", ends=today_local() + timedelta(days=90))
    for _ in range(2):
        await _run(today_local())
    async with AsyncSessionLocal() as db:
        got = (await db.scalars(select(Notification).where(Notification.kind == "leave.ending"))).all()
    assert len(got) == 1 and got[0].title.startswith("3 days of ")
    assert MON > today_local()
