"""Shift maths for the monitoring link: the day a check-in belongs to and when an open check-in is closed
(auto-out). Moved out of monitoring_link_service.py; the rules are described at the top of that file.
"""

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import tz as _tz
from app.core.config.ini import cfg
from app.models.shift import Shift
from app.models.user import User

ONE_SECOND = timedelta(seconds=1)


# ---------- Forgotten check-outs ----------
def _is_night(shift: Shift | None) -> bool:
    return shift is not None and (shift.is_night_shift or shift.end_time <= shift.start_time)


def shift_day(at: datetime, shift: Shift | None) -> date:
    """The day the shift started: a night-shift check-in at 00:30 (before the shift's end time) belongs to the
    shift that began the evening before (the same day the CRM gives a regularization of that shift)."""
    local = at.astimezone(_tz())
    if _is_night(shift) and local.time() < shift.end_time:
        return local.date() - timedelta(days=1)
    return local.date()


async def _shift_of(db: AsyncSession, user_id: int) -> Shift | None:
    shift_id = await db.scalar(select(User.shift_id).where(User.id == user_id))
    return await db.get(Shift, shift_id) if shift_id else None


def _shift_end(day: date, shift: Shift | None) -> datetime:
    """When the shift that started on `day` ends (a night shift ends the next day)."""
    if shift is not None:
        end_day = day + timedelta(days=1) if _is_night(shift) else day
        return datetime.combine(end_day, shift.end_time, _tz()).astimezone(timezone.utc)
    h, m = (int(x) for x in cfg().app.shift_end.split(":"))
    return datetime.combine(day, time(h, m), _tz()).astimezone(timezone.utc)


def _shift_start(day: date, shift: Shift | None) -> datetime:
    """When the shift of `day` starts."""
    if shift is not None:
        start = shift.start_time
    else:
        h, m = (int(x) for x in cfg().app.shift_start.split(":"))
        start = time(h, m)
    return datetime.combine(day, start, _tz()).astimezone(timezone.utc)


def auto_out_at(last_in: datetime, shift: Shift | None) -> datetime:
    """When an open check-in is closed for monitoring: shift end + grace. Off-shift work gets check-in +
    overtime_auto_out_hours instead: a check-in after the shift ended, or so long before it that those hours
    are over before it starts (10:00 for a 21:00 shift). Never later than max_shift_hours after the check-in."""
    c = cfg().monitoring_link
    day = shift_day(last_in, shift)
    end = _shift_end(day, shift)
    overtime = last_in + timedelta(hours=c.overtime_auto_out_hours)
    if last_in >= end or overtime < _shift_start(day, shift):
        planned = overtime
    else:
        planned = end + timedelta(minutes=c.auto_out_grace_minutes)
    return max(
        last_in + ONE_SECOND, min(planned, last_in + timedelta(hours=cfg().attendance.max_shift_hours))
    )


def _window() -> timedelta:
    """Someone really at work checked in less than this long ago. An older open check-in is a forgotten one
    that auto-out hasn't closed yet (jobs were off)."""
    return timedelta(hours=cfg().attendance.max_shift_hours + 1)
