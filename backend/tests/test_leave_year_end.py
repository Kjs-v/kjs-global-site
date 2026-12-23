"""The end of a leave year when something else happened too: an open advance, a changed policy, leave cancelled later. No day
is lost twice, and none escapes the limit."""

from datetime import date

import pytest

from app.core.database import AsyncSessionLocal
from app.models.leave import LeaveRequest
from app.services.leave import ledger, usage
from tests.helpers.leave import D, type_id, uid
from tests.test_leave_credits import AMY, LIVE, _amy, _left, _live, _policy, _rows, _run

DEC, JAN = date(2027, 12, 31), date(2028, 1, 1)


async def _leave(day: date, days, *, advance: bool = False) -> int:
    """Approved leave of so many days, paid from the balance or as an advance."""
    async with AsyncSessionLocal() as db:
        amy, casual = await uid(AMY), await type_id()
        req = LeaveRequest(
            user_id=amy,
            leave_type="casual",
            start_date=day,
            end_date=day,
            reason="Test",
            status="approved",
            stage="hr",
            counted=True,
        )
        db.add(req)
        await db.flush()
        row = {"user_id": amy, "type_id": casual, "kind": "deduct", "request_id": req.id}
        if advance:
            await ledger.post(db, **row, days=-D(days), effective_on=day, key=f"t:{req.id}")
        else:
            assert await ledger.take(db, **row, days=D(days), on=day, key=f"t:{req.id}") == 0
        await db.commit()
        return req.id


async def _cancel(leave: int) -> None:
    async with AsyncSessionLocal() as db:
        await usage.reverse(db, await db.get(LeaveRequest, leave), None)
        await db.commit()


async def test_days_that_end_pay_the_open_advance_first(client):
    await _amy()
    await _live()
    await _policy(3, "yearly")
    await _run(LIVE)
    taken = await _leave(date(2027, 3, 1), 3)
    await _leave(date(2027, 4, 1), 3, advance=True)
    await _cancel(taken)  # 3 days are back, 3 are owed
    assert await _left(DEC) == 0
    await _run(JAN)
    assert await _left(JAN) == 3  # the new year's: the 3 old ones paid the advance, nothing is owed
    assert await _rows("expiry") == []


async def test_only_what_the_advance_does_not_need_ends(client):
    await _amy()
    await _live()
    await _policy(5, "yearly")
    await _run(LIVE)
    taken = await _leave(date(2027, 3, 1), 5)
    await _leave(date(2027, 4, 1), 2, advance=True)
    await _cancel(taken)
    await _run(JAN)
    assert await _rows("expiry") == [(DEC, -3, None)] and await _left(JAN) == 5


async def test_carried_days_pay_the_open_advance_before_the_limit(client):
    await _amy()
    await _live()
    await _policy(12, "yearly", unused="carry", carry_limit=D(5))
    await _run(LIVE)
    taken = await _leave(date(2027, 3, 1), 12)
    await _leave(date(2027, 4, 1), 3, advance=True)
    await _cancel(taken)
    assert await _left(DEC) == 9
    await _run(JAN)
    assert await _left(JAN) == 17 and await _rows("expiry") == [(DEC, -4, None)]


@pytest.mark.parametrize("unused, kind", [("expire", "expiry"), ("encash", "encashment")])
async def test_carried_days_end_once_the_policy_no_longer_carries(client, unused, kind):
    await _amy()
    await _live()
    await _policy(12, "yearly", unused="carry")
    await _run(LIVE)
    await _policy(12, "yearly", since=date(2027, 6, 1), unused=unused)
    await _run(DEC)
    assert await _left(DEC) == 12
    for _ in range(2):
        await _run(JAN)
    assert await _rows(kind) == [(DEC, -12, None)] and await _left(JAN) == 12  # only the new year's


async def test_days_hr_gave_without_a_last_day_stay(client):
    from tests.helpers.leave import credit

    amy = await _amy()
    await _live()
    await _policy(12, "yearly")
    await credit(amy, 2, "by hand", on=date(2027, 5, 1))
    await _run(LIVE)
    await _run(JAN)
    assert await _left(JAN) == 14


@pytest.mark.parametrize("months", [None, 3])
async def test_leave_cancelled_after_the_year_ended_meets_the_limit_too(client, months):
    await _amy()
    await _live()
    await _policy(12, "yearly", unused="carry", carry_limit=D(5), carry_expires_months=months)
    await _run(LIVE)
    leave = await _leave(date(2027, 12, 20), 2)
    await _run(JAN)
    assert await _left(JAN) == 17  # 5 carried and the new year's 12
    await _cancel(leave)
    await _cancel(leave)  # a second time gives nothing
    assert await _left(JAN) == 17
    await _run(date(2028, 1, 2))
    assert await _left(date(2028, 1, 2)) == 17


@pytest.mark.parametrize("months", [None, 3])
async def test_below_the_limit_the_cancelled_days_are_carried(client, months):
    await _amy()
    await _live()
    await _policy(12, "yearly", unused="carry", carry_limit=D(5), carry_expires_months=months)
    await _run(LIVE)
    leaves = [await _leave(date(2027, 12, 20), 9), await _leave(date(2027, 12, 21), 1)]
    await _run(JAN)
    assert await _left(JAN) == 14
    await _cancel(leaves[1])
    assert await _left(JAN) == 15  # 3 of 5
    await _cancel(leaves[0])
    assert await _left(JAN) == 17  # 5 of 5, not 12
    assert await _left(date(2028, 4, 1)) == (12 if months else 17)
