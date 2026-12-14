"""Moved from tests/test_call_back.py: shared with other test files."""

from datetime import datetime, time, timedelta, timezone

from app.services.attendance_service import local_day, tz


def _today():
    return local_day(datetime.now(timezone.utc))


def _work(n, back=False):
    """A working (non-Sunday) day n days from today; back=True looks earlier instead (to stay under a limit)."""
    d = _today() + timedelta(days=n)
    while d.weekday() == 6:
        d += timedelta(days=-1 if back else 1)
    return d


def _noon(day):
    return datetime.combine(day, time(12, 0), tzinfo=tz()).astimezone(timezone.utc)
