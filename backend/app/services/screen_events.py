"""Adding the TV's pop-ups (screen_events_service reads them). Kept tiny, with no service imports, so monitoring and
tickets can call it without an import loop. Each adds to the caller's transaction; the caller commits."""

import re
from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.screen import ScreenEvent


async def add(
    db: AsyncSession,
    kind: str,
    source: str | None,
    user_id: int | None = None,
    at: datetime | None = None,
    **data,
) -> None:
    """The same source twice is one pop-up (a push and the catch-up job may both bring one alert). `at`: when it
    happened, if not now (an old alert found late is then too old for the TV, not fresh news)."""
    values = {"kind": kind, "source": source, "user_id": user_id, "data": data} | (
        {"created_at": at} if at else {}
    )
    await db.execute(insert(ScreenEvent).values(**values).on_conflict_do_nothing(index_elements=["source"]))


def _when(value) -> datetime | None:
    """The alert's own time (ISO text with a zone), or None (then now) when it has none or it is not a time."""
    try:
        at = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return min(at, datetime.now(timezone.utc)) if at and at.tzinfo else None  # never in the future


async def lock(db: AsyncSession, alert: dict) -> None:
    """A monitoring lock.requested alert: "PC locked". employee_id is our user id as text (ASCII digits only).
    Locked by an admin: nobody is named, the whole office reads the TV."""
    emp = str(alert.get("employee_id"))
    by_admin = (alert.get("data") or {}).get("kind") == "admin"
    user_id = int(emp) if re.fullmatch(r"[0-9]{1,9}", emp) and not by_admin else None
    await add(db, "pc_locked", f"mon:{alert['id']}", user_id, at=_when(alert.get("created_at")))


async def p1(db: AsyncSession, number: str, title: str) -> None:
    """A P1 ticket raised (or made P1). p1_alert runs once per P1 incident, so no source is needed to stop repeats."""
    await add(db, "p1", None, number=number, title=title[:200])
