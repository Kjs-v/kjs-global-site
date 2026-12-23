"""Leave balances: the ledger (append-only, oldest first, never twice, never the same days for two)."""

import asyncio
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app import clean_test_data
from app.core.clock import today_local
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.leave_ledger import LeaveLedger
from app.models.user import User
from app.services.leave import ledger
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.leave import HR_KEYS, credit, live_since, type_id, uid

L = "/api/v1/leave"


async def _staff(email="amy@kjsindia.com") -> int:
    await make_user(email)
    return await uid(email)


async def _hr(client) -> None:
    await signed_in(client, "hr@kjsindia.com", permissions=HR_KEYS)


async def _adjust(client, user_id: int, add=True, days="2", key="click-0001", **over):
    body = {
        "type_id": await type_id(),
        "add": add,
        "days": days,
        "effective_on": today_local().isoformat(),
        "reason": "Worked on a holiday",
        "key": key,
    } | over
    return await client.post(f"{L}/people/{user_id}/adjust", json=body, headers=HDR)


async def _rows(user_id: int) -> list[LeaveLedger]:
    async with AsyncSessionLocal() as db:
        q = select(LeaveLedger).where(LeaveLedger.user_id == user_id).order_by(LeaveLedger.id)
        return list((await db.scalars(q)).all())


async def _left(user_id: int) -> Decimal:
    async with AsyncSessionLocal() as db:
        return await ledger.available(db, user_id, await type_id())


async def _take(user_id: int, days: str, key: str, kind="deduct") -> Decimal:
    async with AsyncSessionLocal() as db:
        t = await type_id()
        await ledger.lock(db, user_id, t)
        over = await ledger.take(
            db, user_id=user_id, type_id=t, kind=kind, days=Decimal(days), on=today_local(), key=key
        )
        await db.commit()
        return over


# ---------- The database refuses changes ----------
@pytest.mark.parametrize("sql", ["UPDATE leave_ledger SET days = 99", "DELETE FROM leave_ledger"])
async def test_rows_can_never_be_changed_or_deleted(sql):
    amy = await _staff()
    await credit(amy, 5, "a")
    async with AsyncSessionLocal() as db:
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(text(sql))
    assert await _left(amy) == 5


async def test_only_the_clean_up_script_may_empty_it(monkeypatch):
    amy = await _staff()
    await credit(amy, 5, "a")
    async with AsyncSessionLocal() as db:
        await db.execute(text("SET LOCAL kjs.clean_test_data = 'on'"))
        with pytest.raises(DBAPIError, match="append-only"):  # even then nothing can be changed
            await db.execute(text("UPDATE leave_ledger SET days = 99"))
    c = (await clean_test_data.run(out=lambda *_: None))["counts"]
    assert c["tables"]["leave_ledger"] == 1
    assert await clean_test_data._delete_records(c["site"], c["employees"], c["records"]) == [amy]
    assert await _rows(amy) == []
    await credit(amy, 1, "b")
    async with AsyncSessionLocal() as db:  # the pass ended with that commit
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(text("DELETE FROM leave_ledger"))


# ---------- Working out a balance ----------
async def test_everyone_starts_at_nothing():
    assert await _left(await _staff()) == 0


async def test_the_credit_that_ends_first_is_used_first_then_the_oldest():
    amy, today = await _staff(), today_local()
    old = await credit(amy, 2, "old", on=today - timedelta(days=20))
    new = await credit(amy, 2, "new", on=today - timedelta(days=5))
    ending = await credit(amy, 1, "ending", ends=today + timedelta(days=3))
    assert await _take(amy, "3.5", "t") == 0
    assert [(r.credit_id, r.days) for r in (await _rows(amy))[3:]] == [
        (ending, Decimal(-1)),
        (old, Decimal(-2)),
        (new, Decimal("-0.5")),
    ]
    assert await _left(amy) == Decimal("1.5")


async def test_days_that_ended_or_have_not_started_do_not_count():
    amy, today = await _staff(), today_local()
    await credit(amy, 3, "ended", on=today - timedelta(days=9), ends=today - timedelta(days=1))
    await credit(amy, 4, "later", on=today + timedelta(days=1))
    await credit(amy, 1, "last day", ends=today)  # the last day still counts
    assert await _left(amy) == 1
    assert await _take(amy, "2", "t") == 1  # one could not be taken


async def test_an_advance_goes_below_nothing_and_the_next_credit_fills_it():
    amy = await _staff()
    async with AsyncSessionLocal() as db:
        await ledger.post(
            db,
            user_id=amy,
            type_id=await type_id(),
            kind="deduct",
            days=Decimal(-3),
            effective_on=today_local(),
            key="advance",
        )
        await db.commit()
    assert await _left(amy) == -3
    await credit(amy, 5, "next")
    assert await _left(amy) == 2
    assert await _take(amy, "4", "t") == 2  # the filled days can't be taken again


async def test_the_same_key_is_saved_once():
    amy = await _staff()
    assert await credit(amy, 5, "2027-01") is not None
    assert await credit(amy, 5, "2027-01") is None
    assert await _left(amy) == 5


async def test_two_at_once_never_take_the_same_days():
    amy = await _staff()
    await credit(amy, 5, "a")
    over = await asyncio.gather(_take(amy, "4", "one"), _take(amy, "4", "two"))
    assert sorted(over) == [0, 3]
    assert await _left(amy) == 0


# ---------- HR adds and takes ----------
async def test_hr_adds_and_takes_and_it_is_in_the_activity_log_without_the_reason(client):
    amy = await _staff()
    await live_since()
    await _hr(client)
    r = await _adjust(client, amy, days="2.5")
    assert r.status_code == 200, r.text
    casual = next(b for b in r.json() if b["code"] == "casual")
    assert casual["available"] == 2.5
    r = await _adjust(client, amy, add=False, days="1", key="click-0002")
    assert next(b for b in r.json() if b["code"] == "casual")["available"] == 1.5
    async with AsyncSessionLocal() as db:
        logs = (await db.scalars(select(AuditLog).where(AuditLog.action == "leave.adjusted"))).all()
    assert [x.after["days"] for x in logs] == ["2.5", "-1"]
    assert "holiday" not in str([x.after for x in logs])


async def test_a_double_click_counts_once(client):
    amy = await _staff()
    await live_since()
    await _hr(client)
    for _ in range(2):
        assert (await _adjust(client, amy)).status_code == 200
    for _ in range(2):
        assert (await _adjust(client, amy, add=False, days="1", key="click-0002")).status_code == 200
    assert await _left(amy) == 1 and len(await _rows(amy)) == 2


async def test_taking_more_than_there_is_changes_nothing(client):
    amy = await _staff()
    await live_since()
    await _hr(client)
    await _adjust(client, amy, days="2")
    r = await _adjust(client, amy, add=False, days="3", key="click-0002")
    assert r.status_code == 409 and r.json()["code"] == "not_enough"
    assert await _left(amy) == 2  # not even the 2 that were there


@pytest.mark.parametrize(
    "over,code",
    [
        ({"days": "0"}, "bad_days"),
        ({"days": "-1"}, "bad_days"),
        ({"days": "61"}, "bad_days"),
        ({"effective_on": "2020-01-01"}, "before_go_live"),
        ({"expires_on": "2020-01-01"}, "bad_expiry"),
        ({"add": False, "effective_on": "2099-01-01"}, "future_day"),
    ],
)
async def test_adjustments_that_make_no_sense(client, over, code):
    amy = await _staff()
    await live_since()
    await _hr(client)
    r = await _adjust(client, amy, **over)
    assert r.status_code == 422 and r.json()["code"] == code
    assert await _rows(amy) == []


async def test_other_refusals(client):
    amy = await _staff()
    await _hr(client)
    assert (await _adjust(client, amy)).json()["code"] == "not_live"  # no go-live date yet
    await live_since()
    assert (await _adjust(client, amy, type_id=await type_id("unpaid"))).json()["code"] == "no_balance"
    assert (await _adjust(client, amy, days="1.234")).status_code == 422
    assert (await _adjust(client, amy, reason="  ")).status_code == 422
    assert (await _adjust(client, 999999)).status_code == 404
    r = await _adjust(client, await uid("hr@kjsindia.com"))
    assert r.status_code == 403 and r.json()["code"] == "own_balance"
    async with AsyncSessionLocal() as db:
        (await db.get(User, amy)).status = "disabled"
        await db.commit()
    assert (await _adjust(client, amy)).json()["code"] == "bad_user"


# ---------- Who sees what ----------
async def test_i_see_only_my_own(client):
    amy, bob = await _staff(), await _staff("bob@kjsindia.com")
    await credit(amy, 5, "a")
    await login(client, "bob@kjsindia.com")
    mine = (await client.get(f"{L}/balance")).json()["balances"]
    assert [b["code"] for b in mine] == ["casual", "sick", "earned"] and not any(b["available"] for b in mine)
    assert (await client.get(f"{L}/ledger")).json()["rows"] == []
    for path in (f"{L}/people/{amy}/balance", f"{L}/people/{amy}/ledger", f"{L}/people/{bob}/balance"):
        assert (await client.get(path)).status_code == 403, path
    assert (await _adjust(client, bob)).status_code == 403
    await login(client, "amy@kjsindia.com")
    assert (await client.get(f"{L}/ledger")).json()["rows"][0]["days"] == 5


@pytest.mark.parametrize("key", HR_KEYS)
async def test_each_hr_permission_reads_but_only_adjust_changes(client, key):
    amy = await _staff()
    await live_since()
    await signed_in(client, "one@kjsindia.com", permissions=[key])
    assert (await client.get(f"{L}/people/{amy}/balance")).status_code == 200
    assert (await _adjust(client, amy)).status_code == (200 if key == "leave.adjust" else 403)


async def test_attendance_manage_alone_sees_no_balances(client):
    amy = await _staff()
    await signed_in(client, "boss@kjsindia.com", permissions=["attendance.manage"])
    assert (await client.get(f"{L}/people/{amy}/balance")).status_code == 403
