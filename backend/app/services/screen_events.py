"""Adding the TV's pop-ups (screen_events_service reads them). Kept tiny, with no service imports, so monitoring and
tickets can call it without an import loop. Each adds to the caller's transaction; the caller commits."""

import re

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.screen import ScreenEvent


async def add(db: AsyncSession, kind: str, source: str | None, user_id: int | None = None, **data) -> None:
    """The same source twice is one pop-up (a push and the catch-up job may both bring one alert)."""
    await db.execute(
        insert(ScreenEvent)
        .values(kind=kind, source=source, user_id=user_id, data=data)
        .on_conflict_do_nothing(index_elements=["source"])
    )


async def lock(db: AsyncSession, alert: dict) -> None:
    """A monitoring lock.requested alert: "PC locked". employee_id is our user id as text (ASCII digits only)."""
    emp = str(alert.get("employee_id"))
    user_id = int(emp) if re.fullmatch(r"[0-9]{1,9}", emp) else None
    await add(db, "pc_locked", f"mon:{alert['id']}", user_id)


async def p1(db: AsyncSession, number: str, title: str) -> None:
    """A P1 ticket raised (or made P1). p1_alert runs once per P1 incident, so no source is needed to stop repeats."""
    await add(db, "p1", None, number=number, title=title[:200])
