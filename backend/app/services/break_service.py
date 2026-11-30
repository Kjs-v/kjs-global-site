"""Breaks: start, end, and closing one left open. Work hours don't change (a break is shown, not deducted).

Starting needs the `breaks` area and an open check-in. Ending never does: nobody may get stuck on a break.
Lock order, always: the attendance row, then the break, then monitoring_link_service's per-person lock.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.attendance import Attendance, AttendancePunch
from app.models.breaks import Break
from app.models.shift import Shift
from app.models.user import User
from app.services import audit_service, monitoring_link_service


async def open_break(db: AsyncSession, user_id: int, lock: bool = False) -> Break | None:
    q = select(Break).where(Break.user_id == user_id, Break.ended_at.is_(None))
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(q)


async def _last_punch(db: AsyncSession, attendance_id: int, kind: str | None = None) -> AttendancePunch | None:
    q = select(AttendancePunch).where(AttendancePunch.attendance_id == attendance_id)
    if kind:
        q = q.where(AttendancePunch.punch_type == kind)
    return await db.scalar(q.order_by(AttendancePunch.punched_at.desc(), AttendancePunch.id.desc()).limit(1))


async def _open_day(db: AsyncSession, user_id: int, now: datetime) -> Attendance | None:
    """The day this person is checked in on, locked. After midnight that can be yesterday's (a night shift),
    with the same max_shift_hours rule as check_out."""
    today = now.astimezone(ZoneInfo(cfg().app.timezone)).date()
    for day in (today, today - timedelta(days=1)):
        row = await db.scalar(select(Attendance).where(Attendance.user_id == user_id, Attendance.day == day)
                              .with_for_update().execution_options(populate_existing=True))
        if row is None or row.check_in_at is None:
            continue
        last = await _last_punch(db, row.id)
        is_in = last.punch_type == "in" if last else row.check_out_at is None  # an older row has no punches
        started = last.punched_at if last else row.check_in_at
        if is_in and (day == today or now - started < timedelta(hours=cfg().attendance.max_shift_hours)):
            return row
        return None  # punched in and out today: yesterday no longer counts
    return None


async def _forgotten_end(db: AsyncSession, b: Break, now: datetime) -> datetime:
    """When a break nobody ended stops: at the auto check-out time of its check-in, never before it started."""
    punch = await _last_punch(db, b.attendance_id, "in")
    if punch is None:
        return b.started_at
    shift_id = await db.scalar(select(User.shift_id).where(User.id == b.user_id))
    shift = await db.get(Shift, shift_id) if shift_id else None
    return max(b.started_at, min(now, monitoring_link_service.auto_out_at(punch.punched_at, shift)))


def close(db: AsyncSession, b: Break, at: datetime, source: str, actor: User | None) -> None:
    b.ended_at, b.end_source = max(at, b.started_at), source
    audit_service.record(db, actor=actor, action="attendance.break_end", entity_type="attendance",
                         entity_id=b.attendance_id, after={"at": b.ended_at.isoformat(), "source": source})


def _wait(since: datetime | None, now: datetime) -> None:
    if since is not None and now - since < timedelta(seconds=cfg().breaks.click_wait_seconds):
        raise AppError(409, "too_soon", "Please wait a few seconds and try again.")


async def start(db: AsyncSession, user: User, now: datetime | None = None) -> None:
    row = await _open_day(db, user.id, now or datetime.now(timezone.utc))
    now = now or datetime.now(timezone.utc)  # after the lock: never earlier than what we waited for
    if row is None:
        raise AppError(409, "not_checked_in", "Please check in first.")
    b = await open_break(db, user.id, lock=True)
    if b is not None:
        if b.attendance_id == row.id:
            raise AppError(409, "already_on_break", "You are already on a break.")
        close(db, b, await _forgotten_end(db, b, now), "auto", user)  # left open on an earlier day
        await db.flush()
    _wait(await db.scalar(select(Break.ended_at).where(Break.user_id == user.id, Break.attendance_id == row.id)
                          .order_by(Break.started_at.desc(), Break.id.desc()).limit(1)), now)
    db.add(Break(user_id=user.id, attendance_id=row.id, started_at=now))
    await db.flush()
    await monitoring_link_service.on_break_start(db, user.id, now)  # same transaction: no break without its event
    audit_service.record(db, actor=user, action="attendance.break_start", entity_type="attendance",
                         entity_id=row.id, after={"at": now.isoformat()})
    await db.commit()


async def end(db: AsyncSession, user: User, now: datetime | None = None) -> None:
    row = await _open_day(db, user.id, now or datetime.now(timezone.utc))  # its lock first (lock order)
    now = now or datetime.now(timezone.utc)
    b = await open_break(db, user.id, lock=True)
    if b is None:
        raise AppError(409, "not_on_break", "You are not on a break.")
    if row is None or b.attendance_id != row.id:
        # Left open: its check-in is no longer open. Nothing is sent: a break_end would start monitoring again.
        close(db, b, await _forgotten_end(db, b, now), "auto", user)
    else:
        _wait(b.started_at, now)
        close(db, b, now, "button", user)
        await db.flush()
        await monitoring_link_service.on_break_end(db, user.id, now)
    await db.commit()


async def on_check_out(db: AsyncSession, user: User, row: Attendance, now: datetime) -> None:
    """Called by attendance_service.check_out, inside its transaction: checking out ends the break."""
    b = await open_break(db, user.id, lock=True)
    if b is None:
        return
    if b.attendance_id == row.id:
        close(db, b, now, "check_out", user)
    else:
        close(db, b, await _forgotten_end(db, b, now), "auto", user)


async def on_check_in(db: AsyncSession, user: User, now: datetime) -> None:
    """Called by attendance_service.check_in, inside its transaction: a break left open on an earlier day ends."""
    b = await open_break(db, user.id, lock=True)
    if b is not None:
        close(db, b, await _forgotten_end(db, b, now), "auto", user)


async def lock_open_break(db: AsyncSession, user_id: int) -> Break | None:
    """The open break, locked in the lock order (its attendance row first)."""
    b = await open_break(db, user_id)
    if b is None:
        return None
    await db.execute(select(Attendance.id).where(Attendance.id == b.attendance_id).with_for_update())
    return await open_break(db, user_id, lock=True)


async def on_regularization(db: AsyncSession, row: Attendance, now: datetime) -> None:
    """Called when a fix is approved (the row is locked): breaks stay inside the corrected times."""
    out = row.check_out_at if row.check_out_at and row.check_out_at <= now else None
    for b in (await db.scalars(select(Break).where(Break.attendance_id == row.id).with_for_update())).all():
        start, end = max(b.started_at, row.check_in_at), b.ended_at
        if out is not None:
            start = min(start, out)
            end = out if end is None else min(end, out)
            if b.ended_at is None:
                b.end_source = "auto"
        if end is not None:
            end = max(end, start)
        b.started_at, b.ended_at = start, end
