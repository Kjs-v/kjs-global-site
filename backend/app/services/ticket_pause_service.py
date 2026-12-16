"""Tickets: On hold pauses the resolution SLA, and leaving Open counts as the response (14 Dec 2026).

- A status ticked "pause" in the ticket settings (On hold, Waiting for reply) pauses the resolution clock while the
  ticket is in it. tickets.sla_paused_at = on hold since; the deadline shown moves on with the clock meanwhile.
- When the pause ends, the row that ends it (the status row leaving On hold, or a severity row changed while on
  hold, which ends this pause and starts a new one at once) keeps when it began (detail.paused_since), so
  ticket_sla_service.clock gives that time back whenever it works the deadline out again.
- A ticket already late when put on hold stays late (no pause).
- A ticket moved out of the first status (Open) to any other has been responded to, whoever moves it.
Kept apart from ticket_service / ticket_sla_service (those files are at their size limit).
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ticket import Ticket, TicketEvent


def pause_keys(settings: dict) -> list[str]:
    return [x["key"] for x in settings["statuses"] if x.get("pause")]


def paused_for(t: Ticket, now: datetime | None = None) -> timedelta:
    """How long the ticket has been on hold so far (0 if it isn't): its resolution deadline moves on by this."""
    if not t.sla_paused_at:
        return timedelta(0)
    return max((now or datetime.now(timezone.utc)) - t.sla_paused_at, timedelta(0))


def resolve_start(now: datetime):
    """SQL: where the resolution clock counts from (sla_from, else created_at) plus the time on hold so far."""
    on_hold = func.coalesce(func.greatest(literal(now) - Ticket.sla_paused_at, timedelta(0)), timedelta(0))
    return func.coalesce(Ticket.sla_from, Ticket.created_at) + on_hold


def left_first(t: Ticket, was: str, settings: dict, now: datetime) -> None:
    """Any status change (closing too: it always asks why) is the response, the first time. Not only leaving the
    list's first status: after the super admin reorders the list, old tickets sit in a status that is no longer first.
    `settings` is unused, kept so the callers stay as they are."""
    if t.first_response_at is None and was != t.status:
        t.first_response_at = now


def end_pause(t: Ticket, event: TicketEvent, settings: dict, split: bool = False) -> bool:
    """The pause ends at this row: the ticket leaves its paused statuses (a status row), or its severity changes
    while on hold (split=True: start_pause starts a new one at once, so the new severity counts from now). The row
    keeps when the pause began (detail.paused_since). Call before the row is added (a JSON detail changed after
    that is not saved). True: a pause ended (work the clock out again)."""
    if t.sla_paused_at is None or (not split and t.status in pause_keys(settings)):
        return False
    event.detail = {**event.detail, "paused_since": t.sla_paused_at.isoformat()}
    t.sla_paused_at = None
    return True


def on_change(t: Ticket, before: dict, events: list[TicketEvent], settings: dict, now: datetime) -> None:
    """update_ticket, before its rows are added: the response when its status changed, and the pause its status or
    severity change ends."""
    status_row = next((e for e in events if e.kind == "status"), None)
    if status_row is not None:
        left_first(t, before["status"], settings, now)
        end_pause(t, status_row, settings)
    if before["severity"] != t.severity and t.status in pause_keys(settings):
        end_pause(t, next(e for e in events if e.kind == "severity"), settings, split=True)


async def start_pause(db: AsyncSession, t: Ticket, before: dict, settings: dict, now: datetime) -> None:
    """update_ticket, after the clock was worked out: on hold (just put there, its severity just changed, or late
    until a lower severity) pauses from now, unless it is late (a late ticket stays late)."""
    moved = before["status"] != t.status or before["severity"] != t.severity
    if not moved or t.status not in pause_keys(settings) or t.sla_paused_at is not None:
        return
    h = next((x["resolve_hours"] for x in settings["severities"] if x["key"] == t.severity), None)
    if h is None or (t.sla_from or t.created_at) + timedelta(hours=h) > now:
        # The database's time, as the Activity row that will end the pause gets (one clock for both ends)
        t.sla_paused_at = await db.scalar(select(func.now()))


async def close(db: AsyncSession, t: Ticket, row: TicketEvent, settings: dict, now: datetime) -> None:
    """A ticket closed by a board or the System (row: its status row): the response (its status changed), and the time
    on hold given back (the deadline it is judged against moves on)."""
    was, t.status, t.done_at, t.updated_at = t.status, row.detail["to"], now, now
    left_first(t, was, settings, now)
    ended = end_pause(t, row, settings)
    db.add(row)
    if ended:
        from app.services import (
            ticket_sla_service,
        )  # here: it imports ticket_service, which imports this module

        await ticket_sla_service.set_clock(db, t, settings)


def paused_since(detail) -> datetime | None:
    """When the pause this row ends began (None: the row ends no pause, or the value is unreadable)."""
    v = detail.get("paused_since") if isinstance(detail, dict) else None
    try:
        at = datetime.fromisoformat(v) if isinstance(v, str) else None
    except ValueError:
        return None
    return at if at is not None and at.tzinfo is not None else None


def give_back(
    detail, at: datetime, seen: list, start: datetime, deadline, hours: dict, severity: str
) -> tuple:
    """For ticket_sla_service.clock(): the pause this row ends moves every moment before it on by its length; a
    severity seen during the pause counts from its end (no clock ran in between). The deadline moves on by the
    pause, or less if a stricter severity set during it says so. Returns (seen, start, deadline)."""
    since = paused_since(detail)
    if since is None or since >= at:
        return seen, start, deadline
    gap = at - since
    seen = [(a + gap if a < since else at, s) for a, s in seen]
    if deadline is not None:
        h = hours.get(severity)
        moved = min(a for a, s in seen if s in hours and hours[s] <= h) + timedelta(hours=h) if h else None
        deadline = min(deadline + gap, moved) if moved is not None else deadline + gap
    return seen, start + gap if start < since else start, deadline
