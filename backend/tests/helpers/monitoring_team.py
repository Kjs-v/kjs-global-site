"""Moved from tests/test_monitoring_team.py: shared with other test files."""

from datetime import timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.services import attendance_service as att
from tests.conftest import make_user

NOON = att.to_utc(att.today_local(), "12:00")  # a fixed time of today for the service tests


async def _person(email, **fields) -> User:
    await make_user(email, permissions=fields.pop("permissions", ["leads.view"]))
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == email))
        for k, v in fields.items():
            setattr(u, k, v)
        await db.commit()
        await db.refresh(u)
        return u


async def _in(u: User, hours_ago=2.0, out_ago=None):
    async with AsyncSessionLocal() as db:
        await att.check_in(db, await db.merge(u), now=NOON - timedelta(hours=hours_ago))
        if out_ago is not None:
            await att.check_out(db, await db.merge(u), now=NOON - timedelta(hours=out_ago))
