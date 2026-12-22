"""Shared by the leave balance tests."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.clock import today_local
from app.core.database import AsyncSessionLocal
from app.models.leave_ledger import LeaveSettings, LeaveType
from app.models.user import User
from app.services.leave import ledger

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
