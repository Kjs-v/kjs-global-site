"""Time helpers for tests."""

from datetime import date, datetime

from app.services import attendance_service as att


def ist(d: str, hhmm: str) -> datetime:
    return att.to_utc(date.fromisoformat(d), hhmm)
