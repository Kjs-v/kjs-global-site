"""What HR can pick in a policy since migration 0078: days every N days, a limit on encashing, a mix at the year's end, and
days that never pay for the next year's leave."""

from datetime import date, timedelta

import pytest

from app.core.database import AsyncSessionLocal
from app.models.leave_ledger import LeavePolicy
from app.models.user import User
from app.services.leave import schedule
from tests.helpers.leave import D, uid
from tests.test_leave_credits import AMY, LIVE, _amy, _left, _live, _off, _on, _policy, _rows, _run
from tests.test_leave_policies import _add, _hr
from tests.test_leave_year_end import DEC, JAN, _cancel, _leave


async def _every(n: int, days=1, **over) -> None:
    await _policy(D(days) * (365 // n), "days", every_days=n, credit_days=D(days), **over)


# ---------- Every N days (no database) ----------
@pytest.mark.parametrize("year", [2027, 2028])  # 365 and 366 days
@pytest.mark.parametrize("n", [1, 7, 20, 45, 183, 365])
@pytest.mark.parametrize("since", [None, (3, 15)])
def test_the_periods_follow_each_other_without_a_gap(year, n, since):
    p = LeavePolicy(
        credit_every="days", every_days=n, credit_days=D(1), entitlement=D(1), cycle_start_month=1
    )
    first = date(year, *since) if since else None
    day, total = date(year, 1, 1), 0
    while day <= date(year, 12, 31):
        period = schedule.period_at(p, day, first)
        assert period.start == day and period.cycle_end == date(year, 12, 31)
        assert schedule.period_at(p, period.end, first) == period
        total, day = total + period.days, period.end + timedelta(days=1)
    whole = (date(year, 12, 31) - (first or date(year, 1, 1))).days + 1
    assert day == date(year + 1, 1, 1) and total == whole // n


# ---------- Every N days, given ----------
async def test_a_day_every_20_days(client):
    await _amy()
    await _live()
    await _every(20)
    assert (await _run(LIVE))["credits"] == 1
    assert (await _run(date(2027, 1, 20)))["credits"] == 0
    assert (await _run(date(2027, 1, 21)))["credits"] == 1
    assert (await _run(date(2027, 1, 21)))["credits"] == 0
    await _run(DEC)  # a late run catches up
    assert await _left(DEC) == 18
    await _run(JAN)
    assert await _left(JAN) == 1  # the count starts again, the 5 last days gave nothing


async def test_at_the_end_of_the_20_days(client):
    await _amy()
    await _live()
    await _every(20, timing="accrued")
    assert (await _run(date(2027, 1, 19)))["credits"] == 0
    assert (await _run(date(2027, 1, 20)))["credits"] == 1
    await _run(DEC)
    assert await _left(DEC) == 18


@pytest.mark.parametrize("prorate", [True, False])
async def test_a_joiner_counts_from_their_own_day(client, prorate):
    await _amy(joined=date(2027, 3, 15))
    await _live()
    await _every(20, prorate=prorate)
    await _run(date(2027, 4, 4))
    assert [(d, n) for d, n, _ in await _rows()] == [(date(2027, 3, 15), 1), (date(2027, 4, 4), 1)]


async def test_switched_off_and_on_gives_only_the_share_of_the_open_days(client):
    await _amy()
    await _live()
    await _every(20, timing="accrued")
    await _off(date(2027, 1, 10))
    await _on(date(2027, 1, 16))
    await _run(date(2027, 1, 20))
    assert [n for _, n, _ in await _rows()] == [0.5, 0.25]  # 10 and 5 of 20 days


# ---------- Encash, with a limit ----------
@pytest.mark.parametrize(
    "limit, cash, ended", [(None, 12, 0), (15, 12, 0), (12, 12, 0), (5, 5, 7), (0, 0, 12), ("2.5", 2.5, 9.5)]
)
@pytest.mark.parametrize("every", ["yearly", "monthly"])
async def test_encashed_up_to_the_limit(client, limit, cash, ended, every):
    await _amy()
    await _live()
    await _policy(12, every, unused="encash", encash_limit=None if limit is None else D(limit))
    await _run(DEC)
    for _ in range(2):
        await _run(JAN)
    assert -sum(n for _, n, _ in await _rows("encashment")) == cash
    assert -sum(n for _, n, _ in await _rows("expiry")) == ended
    assert await _left(JAN) == (12 if every == "yearly" else 1)


async def test_leave_cancelled_later_can_not_pass_the_encash_limit(client):
    await _amy()
    await _live()
    await _policy(12, "yearly", unused="encash", encash_limit=D(5))
    await _run(LIVE)
    leave = await _leave(date(2027, 12, 20), 9)
    await _run(JAN)
    assert await _rows("encashment") == [(DEC, -3, None)]
    await _cancel(leave)
    for day in (date(2028, 1, 2), date(2028, 1, 3)):
        await _run(day)
    assert -sum(n for _, n, _ in await _rows("encashment")) == 5
    assert -sum(n for _, n, _ in await _rows("expiry")) == 7
    assert await _left(date(2028, 1, 3)) == 12


# ---------- A mix ----------
@pytest.mark.parametrize("months", [None, 3])
@pytest.mark.parametrize(
    "used, cash_limit, carried, cash, ended",
    [
        (0, 4, 5, 4, 3),
        (3, 4, 5, 4, 0),
        (5, 4, 5, 2, 0),
        (8, 4, 4, 0, 0),
        (0, None, 5, 7, 0),
        (12, 4, 0, 0, 0),
    ],
)
async def test_some_carried_some_encashed_the_rest_ends(
    client, used, cash_limit, carried, cash, ended, months
):
    await _amy()
    await _live()
    limit = None if cash_limit is None else D(cash_limit)
    await _policy(
        12, "yearly", unused="mix", carry_limit=D(5), encash_limit=limit, carry_expires_months=months
    )
    await _run(LIVE)
    if used:
        await _leave(date(2027, 6, 1), used)
    for _ in range(2):
        await _run(JAN)
    assert await _left(JAN) == 12 + carried
    assert -sum(n for _, n, _ in await _rows("encashment")) == cash
    assert -sum(n for _, n, _ in await _rows("expiry")) == ended


async def test_a_mix_after_a_late_cancel_fills_carry_then_cash_then_ends(client):
    await _amy()
    await _live()
    await _policy(12, "yearly", unused="mix", carry_limit=D(5), encash_limit=D(4))
    await _run(LIVE)
    leave = await _leave(date(2027, 12, 20), 9)
    await _run(JAN)
    assert await _left(JAN) == 15 and await _rows("encashment") == []
    await _cancel(leave)
    assert await _left(JAN) == 17
    assert await _rows("encashment") == [(DEC, -4, None)] and await _rows("expiry") == [(DEC, -3, None)]


# ---------- Days that never pay for the next year ----------
@pytest.mark.parametrize("pays, after", [(True, 3), (False, 0)])
async def test_an_advance_for_january(client, pays, after):
    await _amy()
    await _live()
    await _policy(3, "yearly", pay_next_year=pays)
    await _run(LIVE)
    await _leave(date(2028, 1, 10), 3, advance=True)
    if not pays:  # still theirs to use in December: the advance must not hold them
        async with AsyncSessionLocal() as db:
            from app.services.leave import ledger
            from tests.helpers.leave import type_id

            lots, owed = ledger.work_out(await ledger.rows_of(db, await uid(AMY), await type_id()), DEC)
        assert sum(x.left for x in lots) == 3 and owed == 3
    await _run(JAN)
    assert await _left(JAN) == after
    assert await _rows("expiry") == ([] if pays else [(DEC, -3, None)])


async def test_an_advance_of_the_same_year_is_always_paid(client):
    await _amy()
    await _live()
    await _policy(12, "monthly", pay_next_year=False)
    await _leave(date(2027, 1, 5), 2, advance=True)
    await _run(date(2027, 3, 1))
    assert await _left(date(2027, 3, 1)) == 1


async def test_days_keep_the_rule_they_were_given_under(client):
    await _amy()
    await _live()
    await _policy(3, "yearly", pay_next_year=False)
    await _run(LIVE)
    await _policy(3, "yearly", since=date(2027, 6, 1), pay_next_year=True)
    await _leave(date(2028, 1, 10), 3, advance=True)
    await _run(JAN)
    assert await _rows("expiry") == [(DEC, -3, None)]


# ---------- What HR may send ----------
DAYS = {"credit_every": "days", "entitlement": None, "every_days": 20, "credit_days": "1"}
NONE = {"carry_limit": None, "carry_expires_months": None}


async def test_the_year_is_worked_out_and_comes_back(client):
    await _hr(client)
    r = await _add(client, **DAYS)
    assert r.status_code == 201, r.text
    assert (r.json()["entitlement"], r.json()["every_days"], r.json()["credit_days"]) == (18, 20, 1)
    r = await _add(client, "sick", unused="mix", encash_limit="4")
    assert (r.json()["unused"], r.json()["carry_limit"], r.json()["encash_limit"]) == ("mix", 5.5, 4)
    r = await _add(client, "earned", unused="encash", pay_next_year=False, **NONE)
    assert r.json()["encash_limit"] is None and r.json()["pay_next_year"] is False


@pytest.mark.parametrize(
    "bad",
    [
        DAYS | {"every_days": None},
        DAYS | {"every_days": 0},
        DAYS | {"every_days": 366},
        DAYS | {"credit_days": "0"},
        DAYS | {"credit_days": None},
        DAYS | {"entitlement": "18"},  # two answers to one question
        DAYS | {"every_days": 1, "credit_days": "3"},  # 1,095 a year
        {"entitlement": None},
        {"every_days": 20},  # monthly
        {"encash_limit": "4"},  # carry
        {"unused": "mix", "carry_limit": None},
        {"unused": "encash", "encash_limit": "-1"} | NONE,
        {"unused": "expire", "encash_limit": "4"} | NONE,
        {"pay_next_year": False},  # days that are carried on
    ],
)
async def test_options_that_make_no_sense(client, bad):
    await _hr(client)
    assert (await _add(client, **bad)).status_code == 422


async def test_joining_date_after_the_year_started_is_read_from_the_person(client):
    """Next year they count from its first day, like everyone."""
    await _amy(joined=date(2027, 3, 15))
    await _live()
    await _every(20)
    await _run(date(2028, 1, 21))
    async with AsyncSessionLocal() as db:
        assert (await db.get(User, await uid(AMY))).joined_on == date(2027, 3, 15)
    assert [d for d, _, _ in await _rows()][-2:] == [JAN, date(2028, 1, 21)]
