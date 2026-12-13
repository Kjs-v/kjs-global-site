"""Moved from tests/test_tickets_sla.py: shared with other test files."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.notification import Notification
from app.models.ticket import Ticket
from app.services import ticket_settings_service
from tests.helpers.tickets_list import uid


async def kinds(email: str) -> list[str]:
    async with AsyncSessionLocal() as db:
        rows = await db.scalars(
            select(Notification.kind)
            .where(Notification.user_id == await uid(email))
            .order_by(Notification.id)
        )
        return list(rows.all())


async def age(tid: int, minutes: int) -> None:
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, tid)).created_at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        await db.commit()


async def settings(data: dict) -> None:
    async with AsyncSessionLocal() as db:
        row = await ticket_settings_service.get_row(db)
        row.data = {**row.data, **data}
        await db.commit()
