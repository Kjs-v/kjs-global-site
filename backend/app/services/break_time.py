"""Break time per attendance day: the spans of its breaks, and their minutes. Split from break_service.py (file size),
which imports this; use it as break_service.intervals / break_service.minutes."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attendance import Attendance
from app.models.breaks import Break
from app.services.break_service import IDS_PER_QUERY, _forgotten_end, current


async def intervals(
    db: AsyncSession, rows: list[Attendance], now: datetime | None = None
) -> dict[int, list[tuple[datetime, datetime]]]:
    """{attendance id: [(start, end)] of its breaks}. Only the part inside the day's check-in and check-out counts (a
    fix may have moved them). A break still open lasts until now; on an earlier day until it would be closed."""
    now = now or datetime.now(timezone.utc)
    by_id = {r.id: r for r in rows}
    ids, out = list(by_id), {}
    for i in range(0, len(ids), IDS_PER_QUERY):
        for b in (
            await db.scalars(select(Break).where(Break.attendance_id.in_(ids[i : i + IDS_PER_QUERY])))
        ).all():
            row, end = by_id[b.attendance_id], b.ended_at
            if end is None:
                on_now = await current(db, b.user_id, now)
                end = now if on_now is not None and on_now.id == b.id else await _forgotten_end(db, b, now)
            start = max(b.started_at, row.check_in_at or b.started_at)
            end = min(end, row.check_out_at or end)
            out.setdefault(row.id, []).append((start, max(end, start)))
    return out


async def minutes(db: AsyncSession, rows: list[Attendance], now: datetime | None = None) -> dict[int, int]:
    """{attendance id: minutes on breaks that day} (see intervals)."""
    spans = await intervals(db, rows, now)
    return {k: int(sum((e - s for s, e in v), timedelta()).total_seconds() // 60) for k, v in spans.items()}


def outside(start: datetime, end: datetime, cuts: list[tuple[datetime, datetime]]) -> timedelta:
    """How much of [start, end] is outside the cuts (break spans; they may overlap). Zero when end <= start."""
    left, at = timedelta(), start
    for s, e in sorted(cuts):
        if s >= end:
            break
        if e <= at:
            continue
        if s > at:
            left += s - at
        at = e
        if at >= end:
            return left
    return left + max(end - at, timedelta())
