"""Daily summary (mine.md, KJS Bot B3): a morning plan and an evening wrap-up, as a bell notification (no email).
Settings: config/reminders.ini (summary_morning_on/_at, summary_evening_on/_at). Once the KJS Bot chat exists it
copies these too.

- Who: people who use attendance (reminder_service.attendance_users) and every active admin. Working days only
  (not Sunday, not a holiday), not someone on approved leave that day. Once per person per day each (sent_once).
- When: the first job run at or after the time, up to SEND_WINDOW later (a server that was down at 09:30 still
  sends at 10:00; one that comes back in the afternoon doesn't send a "good morning").
- Morning: shift, tickets due by tonight (and how many are already late), new leads, approvals waiting.
  Admins also: who is on leave today, leave requests waiting.
- Evening: hours worked today, days this week with no punch-out, open tickets.
  Admins also: who didn't punch in today (only people whose shift has already started).
Each line only when it applies to the person (tickets only for someone who can see Tickets, and so on).
"""

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day, to_utc, tz
from app.core.config.ini import cfg
from app.core.modules import visible
from app.jobs.runner import job
from app.models.attendance import Attendance
from app.models.leave import LeaveRequest
from app.models.shift import Shift
from app.models.ticket import Ticket, TicketAssignee
from app.models.user import User
from app.services import (
    attendance_service,
    notification_service,
    ticket_service,
    ticket_settings_service,
    updates_service,
)
from app.services.calendar_service import CalendarService, holiday_set
from app.services.monitoring_link.shift_math import _shift_end, _shift_start
from app.services.reminder_service import attendance_users, on_leave, sent_once

log = logging.getLogger(__name__)
SEND_WINDOW = timedelta(hours=3)
NAMES_MAX = 10  # names listed in the admins' lines, then "+N more"
TITLES = {"morning": "Good morning: your day", "evening": "Your day: wrap-up"}


def _names(names: list[str]) -> str:
    names = sorted(names)
    more = len(names) - NAMES_MAX
    return ", ".join(names[:NAMES_MAX]) + (f" +{more} more" if more > 0 else "")


def _hm(at: datetime) -> str:
    return at.astimezone(tz()).strftime("%H:%M")


async def _tickets(db: AsyncSession, u: User, now: datetime, by: datetime | None) -> tuple[int, int]:
    """(open tickets on this person [with a deadline by `by`], of those already late). Late and "due by" only count
    tickets that have a deadline (a severity with resolve hours) and are not on hold (their clock isn't running)."""
    settings = await ticket_settings_service.get_settings(db)
    hours, done = ticket_service._hours(settings, "resolve_hours"), ticket_service._done_keys(settings)
    due = ticket_service._due(settings, "resolve_hours", now)
    timed = Ticket.severity.in_(list(hours)) & Ticket.sla_paused_at.is_(None)
    q = (
        select(func.count(), func.count().filter(timed & (due < now)))
        .select_from(Ticket)
        .join(TicketAssignee, TicketAssignee.ticket_id == Ticket.id)
        .where(TicketAssignee.user_id == u.id, Ticket.deleted_at.is_(None))
    )
    if done:
        q = q.where(Ticket.status.not_in(done))
    if by is not None:
        q = q.where(timed, due <= by)
    total, late = (await db.execute(q)).one()
    return total or 0, (late or 0) if hours else 0


async def _morning(db: AsyncSession, u: User, now: datetime, today: date, worker: bool, shift) -> list[str]:
    lines = []
    if worker:
        lines.append(f"Shift today: {_hm(_shift_start(today, shift))} to {_hm(_shift_end(today, shift))}")
    if visible(u, "tickets"):
        n, late = await _tickets(db, u, now, to_utc(today + timedelta(days=1), "00:00"))
        if n:
            lines.append(f"Tickets due by tonight: {n}" + (f" ({late} already late)" if late else ""))
    c = await updates_service.counters(db, u)
    if c.get("leads") and c["leads"]["all"]:
        lines.append(f"New leads: {c['leads']['all']}")
    if c.get("approvals"):
        lines.append(f"Approvals waiting: {c['approvals']}")
    return lines


async def _evening(db: AsyncSession, u: User, now: datetime, today: date, worker: bool, shift) -> list[str]:
    lines = []
    if worker:
        hours = (await attendance_service.today(db, u, now=now))["hours"]
        lines.append(f"Worked today: {hours:g} h")
        missed = await db.scalar(
            select(func.count()).where(
                Attendance.user_id == u.id,
                Attendance.day >= today - timedelta(days=7),
                Attendance.day < today,
                Attendance.check_in_at.is_not(None),
                Attendance.check_out_at.is_(None),
            )
        )
        if missed:
            lines.append(f"Days this week with no punch-out: {missed} (send a missed-punch request)")
    if visible(u, "tickets"):
        n, late = await _tickets(db, u, now, None)
        if n:
            lines.append(f"Open tickets on you: {n}" + (f" ({late} late)" if late else ""))
    return lines


async def _team(
    db: AsyncSession, which: str, today: date, now: datetime, workers: list[User], away: set, shifts: dict
) -> list[str]:
    """The admins' extra lines."""
    if which == "morning":
        lines = []
        gone = [u.name for u in workers if (u.id, today) in away]
        if gone:
            lines.append(f"On leave today: {_names(gone)}")
        waiting = await db.scalar(select(func.count()).where(LeaveRequest.status == "pending"))
        if waiting:
            lines.append(f"Leave requests waiting: {waiting}")
        return lines
    came = set(
        (
            await db.scalars(
                select(Attendance.user_id).where(Attendance.day == today, Attendance.check_in_at.is_not(None))
            )
        ).all()
    )
    missing = [
        u.name
        for u in workers
        if u.role != "admin"
        and (u.id, today) not in away
        and u.id not in came
        and _shift_start(today, shifts.get(u.shift_id))
        <= now  # a later shift (19:00, a night shift) hasn't begun
    ]
    return [f"Didn't punch in today: {_names(missing)}"] if missing else []


async def _safe_team(db: AsyncSession, *args) -> list[str]:
    """The admins' extra lines; if they fail, the summaries still go out, without them."""
    try:
        async with db.begin_nested():
            return await _team(db, *args)
    except Exception:
        log.exception("summary.team_failed")
        return []


async def _mark_done(db: AsyncSession, user_id: int, key: str) -> None:
    """After a person's summary failed: remember it as done for today. If even that fails, only log it: the
    others' summaries in this run must still be saved."""
    try:
        async with db.begin_nested():
            await sent_once(db, user_id, key)
    except Exception:
        log.exception("summary.mark_failed", extra={"user_id": user_id})


@job("daily_summary", any_time=True)
async def daily_summary(db: AsyncSession, now: datetime | None = None) -> dict:
    """Sends the morning plan and the evening wrap-up (bell only), once a day each, on working days."""
    now = now or datetime.now(timezone.utc)
    c, today, out = cfg().reminders, local_day(now), {"morning": 0, "evening": 0, "failed": 0}
    due = [
        which
        for which, on, at in (
            ("morning", c.summary_morning_on, c.summary_morning_at),
            ("evening", c.summary_evening_on, c.summary_evening_at),
        )
        if on and to_utc(today, at) <= now < to_utc(today, at) + SEND_WINDOW
    ]
    if not due or not CalendarService.is_working_day(today, await holiday_set(db, today.year, today.year)):
        return out
    workers = await attendance_users(db, now)
    admins = (await db.scalars(select(User).where(User.status == "active", User.role == "admin"))).all()
    people = {u.id: u for u in [*workers, *admins]}
    worker_ids = {u.id for u in workers}
    away = await on_leave(db, list(people), {today})
    shifts = {s.id: s for s in (await db.scalars(select(Shift))).all()}
    for which in due:
        team = await _safe_team(db, which, today, now, workers, away, shifts) if admins else []
        build = _morning if which == "morning" else _evening
        for u in people.values():
            key = f"summary_{which}:{today.isoformat()}"
            if (u.id, today) in away:
                continue
            try:  # one person's problem never stops the others' summaries
                async with db.begin_nested():
                    if not await sent_once(db, u.id, key):
                        continue
                    lines = await build(db, u, now, today, u.id in worker_ids, shifts.get(u.shift_id))
                    if u.role == "admin":
                        lines += team
                    notification_service.notify(
                        db,
                        [u.id],
                        f"summary.{which}",
                        TITLES[which],
                        "\n".join(lines) or "Nothing waiting for you.",
                        "/employee/dashboard",
                        email=False,
                    )
                    out[which] += 1
            except Exception:
                log.exception("summary.failed", extra={"user_id": u.id, "which": which})
                out["failed"] += 1
                await _mark_done(db, u.id, key)  # logged once: not tried again every minute today
    await db.commit()
    return out
