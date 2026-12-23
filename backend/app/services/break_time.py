"""Break time per attendance day: the spans of its breaks, and their minutes. Split from break_service.py (file size),
which imports this; use it as break_service.intervals / break_service.minutes."""

from datetime import date, datetime, timedelta, timezone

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


async def my_day(db: AsyncSession, user_id: int, day: date, now: datetime | None = None) -> dict:
    """One person's breaks on an attendance day, oldest first (My activity). A night shift's breaks after midnight
    belong to the day of its check-in. The total is the one the attendance page shows. ended_at None = on it now."""
    now = now or datetime.now(timezone.utc)
    row = await db.scalar(select(Attendance).where(Attendance.user_id == user_id, Attendance.day == day))
    if row is None:
        return {"breaks": [], "total_minutes": 0}
    spans = sorted((await intervals(db, [row], now)).get(row.id, []))
    on_now = await current(db, user_id, now)
    running = on_now is not None and on_now.attendance_id == row.id  # the open break is always the latest one
    out = []
    for i, (start, end) in enumerate(spans):
        is_open = running and i == len(spans) - 1
        if end <= start and not is_open:
            continue  # a fix moved the day's times past it: nothing of it counts
        out.append(
            {
                "started_at": start.isoformat(),
                "ended_at": None if is_open else end.isoformat(),
                "minutes": int((end - start).total_seconds() // 60),
            }
        )
    return {"breaks": out, "total_minutes": (await minutes(db, [row], now)).get(row.id, 0)}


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
