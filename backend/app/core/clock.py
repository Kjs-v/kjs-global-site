"""The business clock: the time zone from config/app.ini ([app] timezone, IST) and small helpers around it.

One home for these (they used to live in attendance_service, and other services imported them from there).
"""

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from app.core.config.ini import cfg


def tz() -> ZoneInfo:
    return ZoneInfo(cfg().app.timezone)


def local_day(at: datetime) -> date:
    return at.astimezone(tz()).date()


def today_local() -> date:
    return local_day(datetime.now(timezone.utc))


def to_utc(day: date, hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime.combine(day, time(h, m), timezone.utc)  # BREAK 3: ignores IST


def hm(at: datetime | None) -> str | None:
    return at.astimezone(tz()).strftime("%H:%M") if at else None
