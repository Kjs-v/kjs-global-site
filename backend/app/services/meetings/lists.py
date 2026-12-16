"""Meeting lists: the Meetings page, and minutes in meetings per attendance day. Split from meeting_service.py
(file size), which imports this."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.attendance import Attendance
from app.models.meetings import Meeting
from app.models.user import User
from app.services import break_service
from app.services.break_time import outside
from app.services.meeting_service import counted_end

LIST_MAX = 2000  # meetings in one list (a year of a big team is far less)


async def _who(db: AsyncSession, viewer: User) -> set[int] | None:
    """Whose meetings this person sees: None = everyone (admins), else themselves and the people who report to them."""
    if viewer.role == "admin":
        return None
    ids = set((await db.scalars(select(User.id).where(User.reporting_to == viewer.id))).all())
    return ids | {viewer.id}


async def _break_spans(db: AsyncSession, meetings: list[Meeting], now: datetime) -> dict[int, list]:
    """{attendance id: break spans} for the days of these meetings."""
    ids = {m.attendance_id for m in meetings if m.attendance_id is not None}
    if not ids:
        return {}
    rows = list((await db.scalars(select(Attendance).where(Attendance.id.in_(ids)))).all())
    return await break_service.intervals(db, rows, now)


def _out(m: Meeting, names: dict[int, str], now: datetime, viewer: User, breaks: dict[int, list]) -> dict:
    end = counted_end(m, now)
    spent = outside(
        m.started_at, end, breaks.get(m.attendance_id, [])
    )  # a break inside it is not meeting time
    return {
        "id": m.id,
        "user_id": m.user_id,
        "name": names.get(m.user_id, ""),
        "kind": m.kind,
        "title": m.title,
        "started_at": m.started_at.isoformat(),
        "ended_at": m.ended_at.isoformat() if m.ended_at else None,
        "end_source": m.end_source,
        "minutes": int(spent.total_seconds() // 60),
        "mom": m.mom,
        "mom_pending": m.ended_at is not None and not m.mom,
        "approval": m.approval,
        "decision_comment": m.decision_comment,
        "from_unlock": m.lock_event_id is not None,
        "mine": m.user_id == viewer.id,
    }


async def listing(db: AsyncSession, viewer: User, start: date, end: date, user_id: int | None = None) -> dict:
    """Meetings that started on [start, end] (local days), newest first; and those waiting for this viewer's
    decision, whenever they started."""
    if end < start or (end - start).days > 92:
        raise AppError(422, "bad_range", "Choose up to 92 days.")
    who = await _who(db, viewer)
    if user_id is not None and who is not None and user_id not in who:
        raise AppError(403, "not_your_team", "You can only see your own meetings and your team's.")
    zone = ZoneInfo(cfg().app.timezone)
    lo = datetime.combine(start, time.min, zone)
    hi = datetime.combine(end + timedelta(days=1), time.min, zone)
    q = select(Meeting).where(Meeting.started_at >= lo, Meeting.started_at < hi)
    if user_id is not None:
        q = q.where(Meeting.user_id == user_id)
    elif who is not None:
        q = q.where(Meeting.user_id.in_(who))
    rows = list((await db.scalars(q.order_by(Meeting.started_at.desc()).limit(LIST_MAX))).all())
    waiting_q = select(Meeting).where(Meeting.approval == "pending", Meeting.user_id != viewer.id)
    if who is not None:
        waiting_q = waiting_q.where(Meeting.user_id.in_(who - {viewer.id}))
    waiting = list((await db.scalars(waiting_q.order_by(Meeting.started_at).limit(LIST_MAX))).all())
    ids = {m.user_id for m in rows + waiting}
    names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(ids or {-1})))).all())
    now = datetime.now(timezone.utc)
    breaks = await _break_spans(db, rows + waiting, now)
    meetings = [_out(m, names, now, viewer, breaks) for m in rows]
    return {
        "meetings": meetings,
        "waiting": [_out(m, names, now, viewer, breaks) for m in waiting],
        "total_minutes": sum(m["minutes"] for m in meetings),
        "mom_pending": sum(1 for m in meetings if m["mom_pending"]),
        "approval_after_minutes": cfg().meetings.approval_after_minutes,
        "mom_min_chars": cfg().meetings.mom_min_chars,
    }


async def minutes(db: AsyncSession, rows: list[Attendance], now: datetime | None = None) -> dict[int, int]:
    """{attendance id: minutes in meetings that day}, inside the day's check-in and check-out (a rejected meeting
    only up to its approval mark), less any break inside a meeting: a meeting made from a laptop unlock covers the
    whole time the laptop was shut, breaks too, and the monitoring server doesn't count those as meeting time."""
    now = now or datetime.now(timezone.utc)
    by_id = {r.id: r for r in rows}
    breaks = await break_service.intervals(db, rows, now)
    total: dict[int, timedelta] = {}
    ids = list(by_id)
    for i in range(0, len(ids), break_service.IDS_PER_QUERY):
        for m in (
            await db.scalars(
                select(Meeting).where(Meeting.attendance_id.in_(ids[i : i + break_service.IDS_PER_QUERY]))
            )
        ).all():
            row = by_id[m.attendance_id]
            s = max(m.started_at, row.check_in_at or m.started_at)
            e = counted_end(m, now)
            e = min(e, row.check_out_at or e)
            total[row.id] = total.get(row.id, timedelta()) + outside(s, e, breaks.get(row.id, []))
    return {k: int(v.total_seconds() // 60) for k, v in total.items()}
