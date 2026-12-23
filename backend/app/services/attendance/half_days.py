"""Half days of approved leave: which days they are, and how such a day counts.

Checking in (or a missed punch approved, or leave approved after the check-in) leaves the day's row "present", so the
leave itself is asked, never the row alone."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.leave import LeaveRequest


async def approved(
    db: AsyncSession, start: date, end: date, user_ids: list[int] | None = None
) -> set[tuple[int, date]]:
    """(user id, day) of every approved half day from start to end. user_ids=None: everyone."""
    q = select(LeaveRequest.user_id, LeaveRequest.start_date).where(
        LeaveRequest.status == "approved",
        LeaveRequest.is_half_day.is_(True),
        LeaveRequest.start_date >= start,
        LeaveRequest.start_date <= end,
    )
    if user_ids is not None:
        q = q.where(LeaveRequest.user_id.in_(user_ids))
    return set((await db.execute(q)).tuples().all())


def count(summary: dict, state: str, came_in: bool, past: bool) -> None:
    """Adds one day to a present / leave / absent summary. A half day is half leave; the other half is present if they
    came, absent if the day is over and they didn't (Vineet, 22 Dec; the same as Monitoring > Reports)."""
    if state == "half_day":
        summary["leave"] += 0.5
        if came_in:
            summary["present"] += 0.5
        elif past:
            summary["absent"] += 0.5
    elif state in summary:
        summary[state] += 1
