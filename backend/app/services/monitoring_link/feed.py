"""The attendance feed the laptop-monitoring server reads: events since a time, one person's events, the
employee list. Moved out of monitoring_link_service.py; the rules are described at the top of that file.
"""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select, text, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.monitoring_link import AttendanceEvent
from app.models.user import User
from app.services.monitoring_link.shift_math import _window

IN, OUT = "punch_in", "punch_out"
# Security limits (in code on purpose, not in an ini): how much one feed request may read
MAX_EVENTS_RANGE = timedelta(
    days=31
)  # longer asks are shortened to their last 31 days (only the end matters)
# Dates outside this range are moved to its edge: near year 1 or 9999 the date maths overflows (a 500)
EARLIEST, LATEST = datetime(2000, 1, 1, tzinfo=timezone.utc), datetime(2200, 1, 1, tzinfo=timezone.utc)


def _clamp(at: datetime) -> datetime:
    return min(max(at, EARLIEST), LATEST)


def _iso(at: datetime) -> str:
    return at.astimezone(timezone.utc).isoformat()  # always with an offset: monitoring refuses naive times


async def _db_now(db: AsyncSession) -> datetime:
    """The database's clock: the same clock that stamps created_at (the feed cursor), so the app's own clock
    running ahead or behind can never make the feed skip rows."""
    return await db.scalar(text("SELECT clock_timestamp()"))


async def _open_sessions(db: AsyncSession, since: datetime | None = None) -> list[tuple[int, int, datetime]]:
    """(last event's id, user id, check-in time) of each person whose last event is not a check-out. `since`: only
    check-ins after it (a later event would also be after it, so nothing is mistaken for open); None = however old.
    Plain values: auto_out commits per person, and a committed ORM row would reload itself (not allowed in
    async code)."""
    latest = (
        select(AttendanceEvent)
        .where(AttendanceEvent.at > since if since is not None else true())
        .distinct(AttendanceEvent.user_id)
        .order_by(AttendanceEvent.user_id, AttendanceEvent.at.desc(), AttendanceEvent.id.desc())
        .subquery()
    )
    ids = [r[0] for r in await db.execute(select(latest.c.id).where(latest.c.event != OUT))]
    if not ids:
        return []
    last = aliased(AttendanceEvent)
    found = await db.execute(
        select(last.id, last.user_id, func.max(AttendanceEvent.at).label("in_at"))
        .join(AttendanceEvent, AttendanceEvent.user_id == last.user_id)
        .where(
            last.id.in_(ids),
            AttendanceEvent.event == IN,
            AttendanceEvent.at <= last.at,
            AttendanceEvent.at > since if since is not None else true(),
        )
        .group_by(last.id, last.user_id)
    )
    return [(r.id, r.user_id, r.in_at) for r in found]


# ---------- Reading (the feed) ----------
def _out(ev: AttendanceEvent) -> dict:
    return {
        "id": str(ev.id),
        "employee_id": str(ev.user_id),
        "event": ev.event,
        "at": _iso(ev.at),
        "break_type": ev.break_type,
    }


async def changes(db: AsyncSession, since: datetime, now: datetime | None = None) -> dict:
    """Events written since `since` (read back feed_overlap_seconds: repeats are fine, the monitoring server
    applies each id once). `server_time` is the next `since`."""
    if since.tzinfo is None:
        raise AppError(422, "naive_time", "`since` needs a time zone offset.")
    since = _clamp(since)
    now = now or await _db_now(db)
    c = cfg().monitoring_link
    rows = list(
        (
            await db.scalars(
                select(AttendanceEvent)
                .where(AttendanceEvent.created_at >= since - timedelta(seconds=c.feed_overlap_seconds))
                .order_by(AttendanceEvent.created_at, AttendanceEvent.id)
                .limit(c.feed_max_rows + 1)
            )
        ).all()
    )
    server_time = now
    if len(rows) > c.feed_max_rows:
        # More than one page: catching up. Cut the page after a whole created_at group (rows written in one
        # transaction share it). The next poll starts at the EARLIER of:
        # - just after that group: old rows move strictly forward (a group bigger than a page can't come back
        #   on every poll for ever);
        # - now - overlap: recent rows keep the full overlap (a slow transaction may still be committing).
        overlap = timedelta(seconds=c.feed_overlap_seconds)
        last_ct = rows[c.feed_max_rows - 1].created_at
        rows = [e for e in rows if e.created_at < last_ct] + list(
            (
                await db.scalars(
                    select(AttendanceEvent)
                    .where(AttendanceEvent.created_at == last_ct)
                    .order_by(AttendanceEvent.id)
                )
            ).all()
        )
        server_time = (
            min(last_ct + timedelta(microseconds=1), now - overlap) + overlap
        )  # we take it off again
    # Also every session still open (its check-in and its breaks), by their own ids: a no-op for the monitoring
    # server when it has them already, but a server that starts (or is switched on) later still learns who is at
    # work, or on a break, right now.
    seen = {e.id for e in rows}
    open_now = [
        and_(AttendanceEvent.user_id == uid, AttendanceEvent.at >= in_at)
        for _, uid, in_at in await _open_sessions(db, now - _window())
    ]
    if open_now:
        rows += [
            e
            for e in (
                await db.scalars(
                    select(AttendanceEvent)
                    .where(or_(*open_now))
                    .order_by(AttendanceEvent.at, AttendanceEvent.id)
                )
            ).all()
            if e.id not in seen
        ]
    return {"server_time": _iso(server_time), "changes": [_out(e) for e in rows]}


async def events_for(db: AsyncSession, employee_id: str, start: datetime, end: datetime) -> dict:
    if start.tzinfo is None or end.tzinfo is None:
        raise AppError(422, "naive_time", "`from` and `to` need a time zone offset.")
    if end < start:
        raise AppError(422, "bad_range", "`to` must be after `from`.")
    start, end = _clamp(start), _clamp(end)
    # A laptop closed through a long leave asks for more than 31 days: answer its last 31 days (the lock
    # decision only needs the recent end). Refusing it would look like "CRM down" to the monitoring server.
    start = max(start, end - MAX_EVENTS_RANGE)
    if not re.fullmatch(r"[0-9]{1,9}", employee_id):  # ASCII digits that fit users.id (isdigit takes "²")
        raise AppError(422, "bad_employee_id", "Unknown employee id.")
    rows = (
        await db.scalars(
            select(AttendanceEvent)
            .where(
                AttendanceEvent.user_id == int(employee_id),
                AttendanceEvent.at >= start,
                AttendanceEvent.at <= end,
            )
            .order_by(AttendanceEvent.at, AttendanceEvent.id)
        )
    ).all()
    return {"changes": [_out(e) for e in rows]}


LISTED = ("active", "disabled")  # pending and rejected sign-ups never worked here: not listed


def _employee_out(u: User) -> dict:
    # "disabled" is sent as it is: the monitoring server revokes laptops only for "exited" (someone who left),
    # so a suspension that is switched back on keeps its laptop. A disabled person can't punch in anyway.
    return {
        "employee_id": str(u.id),
        "name": u.name,
        "email": u.email,
        "department": u.branch or None,
        "manager_id": str(u.reporting_to) if u.reporting_to else None,
        "backup_approver_id": None,
        "status": u.status,
    }


async def employees(db: AsyncSession) -> dict:
    rows = (await db.scalars(select(User).where(User.status.in_(LISTED)).order_by(User.id))).all()
    return {"employees": [_employee_out(u) for u in rows]}
