"""Moved from tests/test_breaks_monitoring.py: shared with other test files."""

from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.monitoring_link import AttendanceEvent
from app.models.user import User
from tests.helpers.clock import ist

DAY, NEXT = "2026-10-26", "2026-10-27"


async def _do(u: User, fn, d: str, hhmm: str, plus: int = 0):
    async with AsyncSessionLocal() as db:
        return await fn(db, await db.merge(u), now=ist(d, hhmm) + timedelta(seconds=plus))


async def _events(u: User) -> list[AttendanceEvent]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(AttendanceEvent)
                    .where(AttendanceEvent.user_id == u.id)
                    .order_by(AttendanceEvent.at, AttendanceEvent.id)
                )
            ).all()
        )


async def _kinds(u: User) -> list[str]:
    return [e.event for e in await _events(u)]


def _sessions(events) -> list[dict]:
    """crm_sync.apply_changes of the monitoring server: sessions with their breaks."""
    out: list[dict] = []
    for e in sorted(events, key=lambda x: x.at):
        s = next((x for x in reversed(out) if x["out"] is None and x["in"] <= e.at), None)
        open_br = next((b for b in s["breaks"] if b[1] is None), None) if s else None
        if e.event == "punch_in" and s is None:
            out.append({"in": e.at, "out": None, "breaks": []})
        elif e.event == "punch_out" and s:
            if open_br:
                open_br[1] = e.at
            s["out"] = e.at
        elif e.event == "break_start" and s and not open_br:
            s["breaks"].append([e.at, None])
        elif e.event == "break_end" and open_br:
            open_br[1] = e.at
    return out


def _laptop(events, at: datetime) -> str:
    s = next(
        (x for x in reversed(_sessions(events)) if x["in"] <= at and (x["out"] is None or x["out"] > at)),
        None,
    )
    if s is None:
        return "OFF_DUTY"
    return "BREAK" if any(b[0] <= at and (b[1] is None or b[1] > at) for b in s["breaks"]) else "WORKING"


def _valid(events) -> bool:
    """in -> (break_start -> break_end)* -> out, times always forward, and monitoring ignores none of them."""
    after = {
        None: {"punch_in"},
        "punch_in": {"punch_out", "break_start"},
        "break_start": {"break_end", "punch_out"},
        "break_end": {"break_start", "punch_out"},
        "punch_out": {"punch_in"},
    }
    prev = None
    for e in events:
        if e.event not in after[prev and prev.event] or (prev and e.at <= prev.at):
            return False
        prev = e
    return True
