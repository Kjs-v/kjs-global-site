"""Breaks: start, end, and closing one left open. Work hours don't change (a break is shown, not deducted).

Starting needs the `breaks` area and an open check-in. Ending never does: nobody may get stuck on a break.
Lock order, always: the attendance row, then the break, then monitoring_link_service's per-person lock.
"""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.jobs.runner import job
from app.models.attendance import Attendance, AttendancePunch
from app.models.breaks import Break
from app.models.shift import Shift
from app.models.user import User
from app.services import audit_service, monitoring_link_service, notification_service
from app.services.monitoring_link import shift_math


async def open_break(db: AsyncSession, user_id: int, lock: bool = False) -> Break | None:
    q = select(Break).where(Break.user_id == user_id, Break.ended_at.is_(None))
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(q)


async def _last_punch(
    db: AsyncSession, attendance_id: int, kind: str | None = None
) -> AttendancePunch | None:
    q = select(AttendancePunch).where(AttendancePunch.attendance_id == attendance_id)
    if kind:
        q = q.where(AttendancePunch.punch_type == kind)
    return await db.scalar(q.order_by(AttendancePunch.punched_at.desc(), AttendancePunch.id.desc()).limit(1))


async def _open_day(db: AsyncSession, user_id: int, now: datetime, lock: bool = True) -> Attendance | None:
    """The day this person is checked in on (locked). After midnight that can be yesterday's (a night shift),
    with the same max_shift_hours rule as check_out."""
    today = now.astimezone(ZoneInfo(cfg().app.timezone)).date()
    for day in (today, today - timedelta(days=1)):
        q = select(Attendance).where(Attendance.user_id == user_id, Attendance.day == day)
        if lock:
            q = q.with_for_update().execution_options(populate_existing=True)
        row = await db.scalar(q)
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
    """When a break nobody ended stops: at the check-out after it, or the auto check-out time of its check-in; never
    before it started."""
    punches = (
        await db.scalars(
            select(AttendancePunch)
            .where(AttendancePunch.attendance_id == b.attendance_id)
            .order_by(AttendancePunch.punched_at, AttendancePunch.id)
        )
    ).all()
    came = next(
        (p.punched_at for p in reversed(punches) if p.punch_type == "in" and p.punched_at <= b.started_at),
        None,
    )
    if came is None:  # an older row without punches, or a fix moved the check-in past the break
        came = (
            await db.scalar(select(Attendance.check_in_at).where(Attendance.id == b.attendance_id))
            or b.started_at
        )
        came = min(came, b.started_at)
    left = next(
        (p.punched_at for p in punches if p.punch_type == "out" and p.punched_at >= b.started_at), now
    )
    shift_id = await db.scalar(select(User.shift_id).where(User.id == b.user_id))
    shift = await db.get(Shift, shift_id) if shift_id else None
    return max(b.started_at, min(now, left, shift_math.auto_out_at(came, shift)))


async def current(db: AsyncSession, user_id: int, now: datetime) -> Break | None:
    """The break this person is on right now. One left open on an earlier day is not: the next check-in closes it."""
    b = await open_break(db, user_id)
    if b is None:
        return None
    row = await _open_day(db, user_id, now, lock=False)
    if (row is not None and row.id == b.attendance_id) or await _still_at_work(db, b, now):
        return b
    return None


async def _still_at_work(db: AsyncSession, b: Break, now: datetime) -> bool:
    """The CRM day was closed early (a fix approved with a check-out later today), but monitoring still counts them
    as at work: until then the break can be ended and tracking must resume."""
    last = await monitoring_link_service.last_event(db, b.user_id)
    if last is None or last.event != monitoring_link_service.BREAK_START:
        return False
    return now < await monitoring_link_service.planned_out(db, last)


def close(db: AsyncSession, b: Break, at: datetime, source: str, actor: User | None) -> None:
    b.ended_at, b.end_source = max(at, b.started_at), source
    audit_service.record(
        db,
        actor=actor,
        action="attendance.break_end",
        entity_type="attendance",
        entity_id=b.attendance_id,
        after={"at": b.ended_at.isoformat(), "source": source},
    )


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
    from app.services import meeting_service  # it imports this module

    m = await meeting_service.open_meeting(db, user.id, lock=True)  # after the break (lock order)
    if m is not None and m.attendance_id == row.id:
        raise AppError(409, "in_meeting", "You are in a meeting. End the meeting first.")
    _wait(
        await db.scalar(
            select(Break.ended_at)
            .where(Break.user_id == user.id, Break.attendance_id == row.id)
            .order_by(Break.started_at.desc(), Break.id.desc())
            .limit(1)
        ),
        now,
    )
    limit = cfg().breaks.daily_limit_minutes
    if limit and (await minutes(db, [row], now)).get(row.id, 0) >= limit:
        raise AppError(409, "break_limit_reached", f"You have used all {limit} minutes of break time today.")
    try:
        async with db.begin_nested():
            db.add(Break(user_id=user.id, attendance_id=row.id, started_at=now))
    except IntegrityError:  # uq_breaks_one_open: another tab was a moment faster
        raise AppError(409, "already_on_break", "You are already on a break.")
    await monitoring_link_service.on_break_start(
        db, user.id, now
    )  # same transaction: no break without its event
    audit_service.record(
        db,
        actor=user,
        action="attendance.break_start",
        entity_type="attendance",
        entity_id=row.id,
        after={"at": now.isoformat()},
    )
    await db.commit()


async def end(db: AsyncSession, user: User, now: datetime | None = None) -> None:
    row = await _open_day(db, user.id, now or datetime.now(timezone.utc))  # its lock first (lock order)
    now = now or datetime.now(timezone.utc)
    b = await open_break(db, user.id, lock=True)
    if b is None:
        raise AppError(409, "not_on_break", "You are not on a break.")
    if (row is None or b.attendance_id != row.id) and not await _still_at_work(db, b, now):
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


async def on_regularization(
    db: AsyncSession, row: Attendance, actor: User, now: datetime | None = None
) -> None:
    """Called when a fix is approved (the row is locked): a day it closes has no open break. Saved times are never
    changed: a wrong fix can be fixed again (views count only the part inside the corrected times)."""
    now = now or datetime.now(timezone.utc)
    if row.check_out_at is None or row.check_out_at > now:
        return
    b = await db.scalar(
        select(Break)
        .where(Break.attendance_id == row.id, Break.ended_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if b is not None:
        close(db, b, row.check_out_at, "auto", actor)


IDS_PER_QUERY = 10_000  # asyncpg refuses more than 32767 values in one query (a long export has more rows)


async def minutes(db: AsyncSession, rows: list[Attendance], now: datetime | None = None) -> dict[int, int]:
    """{attendance id: minutes on breaks that day}. Only the part inside the day's check-in and check-out counts (a
    fix may have moved them). A break still open counts until now; on an earlier day until it would be closed."""
    now = now or datetime.now(timezone.utc)
    by_id = {r.id: r for r in rows}
    ids, total = list(by_id), {}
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
            total[row.id] = total.get(row.id, timedelta()) + max(end - start, timedelta())
    return {k: int(v.total_seconds() // 60) for k, v in total.items()}


# No `breaks` area: someone may still be on a break after it was switched off
@job("break_reminders", any_time=True, module="attendance")
async def remind(db: AsyncSession, now: datetime | None = None) -> dict:
    """Someone who forgot to end a break is working untracked: remind them, then tell their manager. Once each per
    break. Tracking never restarts by itself. A break older than a shift is a forgotten day, not a long break."""
    now = now or datetime.now(timezone.utc)
    c, out = cfg().breaks, {"reminded": 0, "managers_told": 0}
    rows = (
        await db.scalars(
            select(Break)
            .where(
                Break.ended_at.is_(None),
                Break.started_at <= now - timedelta(minutes=min(c.remind_minutes, c.manager_minutes)),
                Break.started_at > now - timedelta(hours=cfg().attendance.max_shift_hours),
                (Break.reminded_at.is_(None)) | (Break.manager_told_at.is_(None)),
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    for b in rows:
        user = await db.get(User, b.user_id)
        if user is None or user.status != "active" or not visible(user, "attendance"):
            continue  # they could not end it
        if await current(db, user.id, now) is None:
            continue  # forgotten, not a long break: the page doesn't show it any more
        mins = int((now - b.started_at).total_seconds() // 60)
        if b.reminded_at is None and mins >= c.remind_minutes:
            b.reminded_at = now
            notification_service.notify(
                db,
                [user.id],
                "attendance.break_long",
                f"You have been on a break for {mins} minutes",
                "Back at work? End the break on the Attendance page.",
                "/employee/attendance",
            )
            out["reminded"] += 1
        if b.manager_told_at is None and mins >= c.manager_minutes:
            b.manager_told_at = now
            boss = await db.get(User, user.reporting_to) if user.reporting_to else None
            if boss is not None and boss.status == "active":
                told = [boss.id]
            else:
                told = list(
                    (
                        await db.scalars(select(User.id).where(User.role == "admin", User.status == "active"))
                    ).all()
                )
            told = [i for i in told if i != user.id]
            if told:
                notification_service.notify(
                    db,
                    told,
                    "attendance.break_long",
                    f"{user.name} has been on a break for {mins} minutes",
                    "They may have forgotten to end it.",
                )
                out["managers_told"] += 1
            await notification_service.copy_to_admins(
                db,
                "attendance.break_long",
                f"{user.name} has been on a break for {mins} minutes",
                "Their manager was told.",
                "/admin/team-attendance",
                actor=user.id,
                told=told,
            )
    await db.commit()
    return out


async def _told_about(db: AsyncSession, user: User) -> list[int]:
    """Their manager, or the admins if they have none (as for a long break)."""
    boss = await db.get(User, user.reporting_to) if user.reporting_to else None
    if boss is not None and boss.status == "active":
        told = [boss.id]
    else:
        told = list(
            (await db.scalars(select(User.id).where(User.role == "admin", User.status == "active"))).all()
        )
    return [i for i in told if i != user.id]


# No `breaks` area: someone may still be on a break after it was switched off
@job("break_limit", any_time=True, module="attendance")
async def end_over_limit(db: AsyncSession, now: datetime | None = None) -> dict:
    """A break that takes the day's breaks past daily_limit_minutes + limit_grace_minutes ends by itself, and tracking
    starts again. The person and their manager are told. Only today's breaks: one left open on an earlier day is a
    forgotten day, closed at the next check-in."""
    now = now or datetime.now(timezone.utc)
    c, out = cfg().breaks, {"ended": 0}
    if not c.daily_limit_minutes:
        return out
    over = timedelta(minutes=c.daily_limit_minutes + c.limit_grace_minutes)
    users = (
        await db.scalars(
            select(Break.user_id).where(
                Break.ended_at.is_(None),
                Break.started_at <= now - timedelta(minutes=1),
                Break.started_at > now - timedelta(hours=cfg().attendance.max_shift_hours),
            )
        )
    ).all()
    for user_id in users:
        row = await _open_day(db, user_id, now)  # the attendance row first (lock order), then the break
        b = await open_break(db, user_id, lock=True)
        if row is None or b is None or b.attendance_id != row.id:
            await db.rollback()
            continue
        used = (await minutes(db, [row], now)).get(row.id, 0)
        if used < over.total_seconds() // 60:
            await db.rollback()
            continue
        user = await db.get(User, user_id)
        close(db, b, now, "limit", None)
        await db.flush()
        await monitoring_link_service.on_break_end(db, user_id, now)
        if user is not None:
            notification_service.notify(
                db,
                [user.id],
                "attendance.break_limit",
                f"Your break was ended: {used} minutes of break today",
                f"The daily break time is {c.daily_limit_minutes} minutes. Monitoring has started again.",
                "/employee/attendance",
            )
            told = await _told_about(db, user)
            if told:
                notification_service.notify(
                    db,
                    told,
                    "attendance.break_limit",
                    f"{user.name}'s break was ended after {used} minutes of break today",
                    f"The daily break time is {c.daily_limit_minutes} minutes.",
                )
        await db.commit()
        out["ended"] += 1
    return out
