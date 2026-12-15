"""Reminders (mine.md, KJS Bot B4), sent as ordinary notifications (bell + email; once the KJS Bot chat exists it
copies them too). Settings: config/reminders.ini. Each reminder goes once: a row in sent_once is inserted first and
the notification is added only if that insert went through, in the same transaction.

1. Not punched in: shift start + punch_in_minutes, until the shift ends. Working days only (not Sunday, not a
   holiday), not on approved leave (a half day too: they may come later), not after a punch-in for that shift day.
2. Still punched in: shift end + punch_out_minutes (up to 12 hours later), while the last punch of that shift day
   is an "in". The shift before is looked at too: once a night shift ends, "now" belongs to the next shift day.
   Night shifts: the shift day is the day the shift started (shift_math.shift_day), as for monitoring.
   Who: active people who can see Attendance and punched at least once in the last 30 days (so admins who never
   punch, and accounts that don't use attendance, are not reminded every day).
3. Ticket due soon: an open ticket, not on hold, whose resolve deadline is within ticket_due_minutes: to its active
   assignees, once per deadline (a reopened or re-graded ticket has a new deadline and may remind again).
"""

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import tz
from app.core.config.ini import cfg
from app.core.modules import visible
from app.jobs.runner import job
from app.models.attendance import AttendancePunch
from app.models.leave import LeaveRequest
from app.models.sent_once import SentOnce
from app.models.shift import Shift
from app.models.ticket import Ticket, TicketAssignee
from app.models.user import User
from app.services import notification_service, ticket_service, ticket_settings_service
from app.services.calendar_service import CalendarService, holiday_set
from app.services.monitoring_link.shift_math import _shift_end, _shift_start, shift_day

log = logging.getLogger(__name__)
USES_ATTENDANCE_DAYS = 30  # "uses attendance" = punched within this many days (not a setting: a definition)
PUNCH_OUT_WINDOW = timedelta(hours=12)  # after this, a forgotten punch-out is the missed-punch request's job


async def sent_once(db: AsyncSession, user_id: int, key: str) -> bool:
    """True the first time for this person and key (the row is saved with the caller's commit), False after."""
    row = await db.execute(
        pg_insert(SentOnce)
        .values(user_id=user_id, key=key[:80])
        .on_conflict_do_nothing(constraint="uq_sent_once_user_key")
        .returning(SentOnce.id)
    )
    return row.scalar() is not None


async def attendance_users(db: AsyncSession, now: datetime) -> list[User]:
    """Active people who can see Attendance and punched in the last USES_ATTENDANCE_DAYS (also the daily summary)."""
    since = now - timedelta(days=USES_ATTENDANCE_DAYS)
    punched = select(AttendancePunch.user_id).where(AttendancePunch.punched_at >= since).distinct()
    users = (await db.scalars(select(User).where(User.status == "active", User.id.in_(punched)))).all()
    return [u for u in users if visible(u, "attendance")]


async def on_leave(db: AsyncSession, ids: list[int], days: set[date]) -> set[tuple[int, date]]:
    rows = await db.execute(
        select(LeaveRequest.user_id, LeaveRequest.start_date, LeaveRequest.end_date).where(
            LeaveRequest.user_id.in_(ids),
            LeaveRequest.status == "approved",
            LeaveRequest.start_date <= max(days),
            LeaveRequest.end_date >= min(days),
        )
    )
    return {(uid, d) for uid, start, end in rows.all() for d in days if start <= d <= end}


async def _punches(
    db: AsyncSession, ids: list[int], since: datetime
) -> dict[int, list[tuple[datetime, str]]]:
    """person -> their punches since `since`, oldest first: (time, "in" / "out"). By the punch TIME, not the
    attendance day it is filed under (a night-shift check-in at 00:30 is filed under the next calendar day)."""
    rows = await db.execute(
        select(AttendancePunch.user_id, AttendancePunch.punched_at, AttendancePunch.punch_type)
        .where(AttendancePunch.user_id.in_(ids), AttendancePunch.punched_at >= since)
        .order_by(AttendancePunch.punched_at, AttendancePunch.id)
    )
    out: dict[int, list[tuple[datetime, str]]] = {}
    for uid, at, kind in rows.all():
        out.setdefault(uid, []).append((at, kind))
    return out


def _needs_punch_in(
    punches: list, start: datetime, early: timedelta, open_for: timedelta, now: datetime
) -> bool:
    """No punch since a little before this shift began, and not still checked in from a recent one."""
    if any(at >= start - early for at, _ in punches):
        return False
    before = [p for p in punches if p[0] < start - early]
    return not (before and before[-1][1] == "in" and now - before[-1][0] < open_for)


def _needs_punch_out(punches: list, start: datetime, end: datetime, early: timedelta) -> bool:
    """The last punch of this shift is an "in" made before the shift ended (one after it is overtime on purpose)."""
    mine = [p for p in punches if p[0] >= start - early]
    return bool(mine) and mine[-1][1] == "in" and mine[-1][0] <= end


async def _remind(db, u, shift, day, punches, leave, holidays, now, c, out) -> None:
    early, open_for = timedelta(minutes=c.early_minutes), timedelta(hours=cfg().attendance.max_shift_hours)
    start, end = _shift_start(day, shift), _shift_end(day, shift)
    if (
        c.punch_in_on
        and start + timedelta(minutes=c.punch_in_minutes) <= now < end
        and _needs_punch_in(punches, start, early, open_for, now)
        and CalendarService.is_working_day(day, holidays)
        and (u.id, day) not in leave
        and await sent_once(db, u.id, f"punch_in:{day.isoformat()}")
    ):
        notification_service.notify(
            db,
            [u.id],
            "attendance.punch_in_reminder",
            "You haven't punched in yet",
            f"Your shift started at {start.astimezone(tz()).strftime('%H:%M')}.",
            "/employee/attendance",
        )
        out["punch_in"] += 1
    # The shift before too: once a night shift ends (05:00), "now" already belongs to the next shift day
    for d in (day, day - timedelta(days=1)):
        start_d, end_d = _shift_start(d, shift), _shift_end(d, shift)
        if (
            c.punch_out_on
            and end_d + timedelta(minutes=c.punch_out_minutes) <= now < end_d + PUNCH_OUT_WINDOW
            and _needs_punch_out(
                [p for p in punches if p[0] < end_d + PUNCH_OUT_WINDOW], start_d, end_d, early
            )
            and await sent_once(db, u.id, f"punch_out:{d.isoformat()}")
        ):
            notification_service.notify(
                db,
                [u.id],
                "attendance.punch_out_reminder",
                "You are still punched in",
                f"Your shift ended at {end_d.astimezone(tz()).strftime('%H:%M')}. Punch out if you are done.",
                "/employee/attendance",
            )
            out["punch_out"] += 1


@job("punch_reminders", any_time=True, module="attendance")
async def punch_reminders(db: AsyncSession, now: datetime | None = None) -> dict:
    """Reminds people who haven't punched in after their shift started, or are still punched in after it ended."""
    now = now or datetime.now(timezone.utc)
    c, out = cfg().reminders, {"punch_in": 0, "punch_out": 0, "failed": 0}
    if not (c.punch_in_on or c.punch_out_on):
        return out
    people = await attendance_users(db, now)
    if not people:
        return out
    shifts = {s.id: s for s in (await db.scalars(select(Shift))).all()}
    day_of = {u.id: shift_day(now, shifts.get(u.shift_id)) for u in people}
    days = set(day_of.values()) | {d - timedelta(days=1) for d in day_of.values()}
    ids = [u.id for u in people]
    # Two days back covers the shift before, its look-back and an open punch-in up to max_shift_hours old
    punches = await _punches(db, ids, now - timedelta(days=2))
    leave = await on_leave(db, ids, days)
    holidays = await holiday_set(db, min(days).year, max(days).year)
    for u in people:
        try:  # one person's problem never stops the others' reminders
            async with db.begin_nested():
                await _remind(
                    db,
                    u,
                    shifts.get(u.shift_id),
                    day_of[u.id],
                    punches.get(u.id, []),
                    leave,
                    holidays,
                    now,
                    c,
                    out,
                )
        except Exception:
            log.exception("reminder.failed", extra={"user_id": u.id})
            out["failed"] += 1
    await (
        db.commit()
    )  # one commit at the end: the job lock (released at the first commit) covers the whole run
    return out


@job("ticket_due_reminders", any_time=True, module="tickets")
async def ticket_due_reminders(db: AsyncSession, now: datetime | None = None) -> dict:
    """Tells a ticket's assignees when its resolve deadline is near (once per deadline)."""
    now = now or datetime.now(timezone.utc)
    c, out = cfg().reminders, {"told": 0}
    if not c.ticket_due_on:
        return out
    settings = await ticket_settings_service.get_settings(db)
    hours = ticket_service._hours(settings, "resolve_hours")
    done = ticket_service._done_keys(settings)
    if not hours:
        return out
    soon = now + timedelta(minutes=c.ticket_due_minutes)
    due = ticket_service._due(settings, "resolve_hours", now)
    q = select(Ticket, due).where(
        Ticket.deleted_at.is_(None),
        Ticket.sla_paused_at.is_(None),  # on hold: the clock isn't running
        Ticket.severity.in_(list(hours)),
        due > now,
        due <= soon,
    )
    if done:
        q = q.where(Ticket.status.not_in(done))
    for t, deadline in (await db.execute(q.order_by(due))).all():
        people = (
            await db.scalars(
                select(TicketAssignee.user_id)
                .join(User, User.id == TicketAssignee.user_id)
                .where(TicketAssignee.ticket_id == t.id, User.status == "active")
            )
        ).all()
        key = f"ticket_due:{t.id}:{int(deadline.timestamp())}"
        fresh = [uid for uid in people if await sent_once(db, uid, key)]
        if fresh:
            minutes = max(1, int((deadline - now).total_seconds() // 60))
            await ticket_service.tell(
                db, t, None, fresh, "ticket.due_soon", f"due in {minutes} min", prefix=settings["prefix"]
            )
            out["told"] += len(fresh)
    await db.commit()
    return out


@job("sent_once_purge", any_time=True)
async def purge(db: AsyncSession, now: datetime | None = None) -> dict:
    """Deletes the records of reminders sent longer ago than reminders.ini keep_days."""
    now = now or datetime.now(timezone.utc)
    old = now - timedelta(days=cfg().reminders.keep_days)
    gone = (await db.execute(delete(SentOnce).where(SentOnce.created_at < old))).rowcount
    await db.commit()
    return {"deleted": gone}
