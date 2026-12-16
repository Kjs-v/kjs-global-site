"""The office TV's numbers: one answer per page (Today, Sales, Support), shared by every TV.

Real data only: an empty database shows zeros, never sample numbers. A part of the portal that is switched off
(modules.ini `off`) gives `null` for its block, so the TV leaves that tile out; the Support page is all tickets, so
with tickets off it answers {"off": true} and the TV skips it. Days are India days (app.ini timezone).

Each page's answer is kept for screen.ini cache_seconds, so ten TVs cost one set of queries. The answer is the same
for everyone who may see the screen: counts only, no names (the people list comes in a later step).
"""

import time as clock_time
from collections.abc import Awaitable, Callable
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import Date, cast, func, select

from app.core import modules
from app.core.clock import tz
from app.core.config.ini import cfg

_cache: dict[str, tuple[float, dict]] = {}


def clear_cache() -> None:
    """Forget every kept answer (tests; a saved setting that changes what a page shows)."""
    _cache.clear()


async def cached(page: str, build: Callable[[], Awaitable[dict]]) -> dict:
    """The page's answer, built again only after cache_seconds."""
    hit = _cache.get(page)
    now = clock_time.monotonic()
    if hit and hit[0] > now:
        return hit[1]
    out = await build()
    _cache[page] = (now + cfg().screen.cache_seconds, out)
    return out


def on(area: str) -> bool:
    """The area is not switched off (admin = on for the screen: it is the super admin's)."""
    return modules.running(area)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def day_start(d: date) -> datetime:
    """Midnight India time of that day, in UTC."""
    return datetime.combine(d, time.min, tz()).astimezone(timezone.utc)


def local_date(column):
    """A timestamp column as its India day, in SQL (for counting per day)."""
    return cast(func.timezone(cfg().app.timezone, column), Date)


def count_per_day(column, *where):
    """SQL: (India day of `column`, how many) per day, for the rows matching `where`."""
    day = local_date(column)
    return select(day, func.count()).where(*where).group_by(day)


def days_back(today: date, n: int) -> list[date]:
    """The last n days, oldest first, today last."""
    return [today - timedelta(days=i) for i in range(n - 1, -1, -1)]


def per_day(rows, days: list[date]) -> list[int]:
    """[(day, count), ...] from SQL -> one count per day of `days` (0 for a day with none)."""
    got = {d: n for d, n in rows}
    return [got.get(d, 0) for d in days]


def percent(part: int, whole: int) -> int | None:
    """Whole-number percent, or None when there is nothing to count (the TV shows a dash, never 0 of 0)."""
    return round(100 * part / whole) if whole else None
