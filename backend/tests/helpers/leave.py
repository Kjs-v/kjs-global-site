"""Shared by the leave balance tests."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.clock import today_local
from app.core.database import AsyncSessionLocal
from app.models.leave_ledger import LeaveSettings, LeaveType
from app.models.user import User
from app.services.leave import ledger
from tests.conftest import HDR, login, make_user

HR_KEYS = ["leave.approve_hr", "leave.manage", "leave.adjust"]
D = Decimal


async def uid(email: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def type_id(code: str = "casual") -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(LeaveType.id).where(LeaveType.code == code))


async def live_since(days_ago: int = 30) -> date:
    """Balances have been running for this long (the API only takes a day ahead)."""
    day = today_local() - timedelta(days=days_ago)
    async with AsyncSessionLocal() as db:
        await db.merge(LeaveSettings(id=1, go_live=day))
        await db.commit()
    return day


async def credit(user_id: int, days, key: str, *, on: date | None = None, ends: date | None = None) -> int:
    async with AsyncSessionLocal() as db:
        new = await ledger.post(
            db,
            user_id=user_id,
            type_id=await type_id(),
            kind="manual_credit",
            days=D(str(days)),
            effective_on=on or today_local(),
            expires_on=ends,
            key=key,
        )
        await db.commit()
        return new


# ---------- Requests ----------
A = "/api/v1/attendance"
MON = today_local() + timedelta(
    days=21 - today_local().weekday()
)  # a Monday ahead: no Sunday, no holiday before Sunday


async def team() -> None:
    """amy reports to mia; hr has the HR step; zed is nobody to amy."""
    for who, perms in (("amy", []), ("mia", []), ("zed", []), ("hr", HR_KEYS)):
        await make_user(f"{who}@kjsindia.com", permissions=["leads.view", *perms])
    async with AsyncSessionLocal() as db:
        (await db.get(User, await uid("amy@kjsindia.com"))).reporting_to = await uid("mia@kjsindia.com")
        await db.commit()


async def send(client, who: str, path: str, body: dict | None = None):
    await login(client, f"{who}@kjsindia.com")
    return await client.post(f"{A}/leaves{path}", json=body or {}, headers=HDR)


def leave_body(first: date, days: int = 1, **over) -> dict:
    last = first + timedelta(days=days - 1)
    return {
        "leave_type": "casual",
        "start_date": first.isoformat(),
        "end_date": last.isoformat(),
        "reason": "A private illness",
    } | over


async def ask(client, first: date = MON, days: int = 1, who: str = "amy", **over) -> int:
    r = await send(client, who, "", leave_body(first, days, **over))
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def both_yes(client, leave: int, **split):
    """The manager's yes, then HR's (the answer)."""
    r = await send(client, "mia", f"/approvals/{leave}", {"approve": True, "step": "manager"})
    assert r.status_code == 200, r.text
    return await send(client, "hr", f"/approvals/{leave}", {"approve": True, "step": "hr", **split})


async def left(who: str = "amy", code: str = "casual") -> float:
    async with AsyncSessionLocal() as db:
        return float(await ledger.available(db, await uid(f"{who}@kjsindia.com"), await type_id(code)))
