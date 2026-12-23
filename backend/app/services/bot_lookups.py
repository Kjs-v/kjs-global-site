"""KJS Bot's lookups that have no /command: only the AI (bot_ai.py) uses them. Each answer comes from the same service
as its page, so who may see what is decided in one place. Text for the person; none of it goes to the AI."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day, tz
from app.models.ticket import Ticket
from app.models.user import User
from app.services import people_service, task_service, ticket_service, ticket_settings_service
from app.services.bot_commands import LIST_MAX
from app.services.calendar_service import list_holidays
from app.services.leave import ledger, lists, policies

ABOUT_MAX = 300  # characters of a ticket's description


def _more(n: int, page: str) -> list[str]:
    return [f"+{n - LIST_MAX} more on the {page} page"] if n > LIST_MAX else []


def _at(at: datetime) -> str:
    return f"{at.astimezone(tz()):%d %b %H:%M}"


async def tasks(db: AsyncSession, u: User, now: datetime) -> str:
    rows = [t for t in await task_service.list_tasks(db, u) if t["status"] != "done"]
    if not rows:
        return "No open tasks on you."
    lines = [f"Open tasks on you: {len(rows)}"]
    for t in rows[:LIST_MAX]:
        when = "" if t["due_at"] is None else " (late)" if t["overdue"] else f" (due {_at(t['due_at'])})"
        lines.append(t["title"] + when)
    return "\n".join(lines + _more(len(rows), "Tasks"))


async def holidays(db: AsyncSession, u: User, now: datetime) -> str:
    today = local_day(now)
    # Next year's too: in December this year's list is over
    rows = [h for y in (today.year, today.year + 1) for h in await list_holidays(db, y) if h.day >= today]
    if not rows:
        return "No more holidays in the calendar yet."
    return "\n".join(["Next holidays:", *(f"{h.day:%a %d %b %Y}: {h.name}" for h in rows[:LIST_MAX])])


async def leave_left(db: AsyncSession, u: User, now: datetime) -> str:
    if not policies.is_live(await policies.go_live(db)):
        return "Leave balances haven't started yet. HR sets the day."
    rows = await ledger.balances(db, u.id)
    if not rows:
        return "You have no leave balance yet."
    lines = ["Leave you have left:"]
    for b in rows:
        extra = f" ({b['pending']:g} more waiting for approval)" if b["pending"] else ""
        lines.append(f"{b['name']}: {b['available']:g} days{extra}")
        if b["next_expiry"]:
            lines.append(f"  {b['next_expiry']['days']:g} of them end on {b['next_expiry']['on']:%d %b %Y}")
    return "\n".join(lines)


async def leave_to_decide(db: AsyncSession, u: User, now: datetime) -> str:
    rows = [r for r in await lists.for_approver(db, u) if r["can_decide"] or r["can_decide_cancel"]]
    if not rows:
        return "No leave request is waiting for you."
    lines = [f"Leave requests waiting for you: {len(rows)}"]
    for r in rows[
        :LIST_MAX
    ]:  # never the reason: it can be about health, and this chat is no place to keep it
        first, last = (datetime.fromisoformat(r[k]) for k in ("start_date", "end_date"))
        days = f"{first:%d %b}" + (f" to {last:%d %b}" if last != first else "")
        what = "asks to cancel" if r["cancel_asked"] else r["type_name"]
        lines.append(f"{r['user_name']}: {days} ({what})")
    return "\n".join(lines + _more(len(rows), "Leave"))


async def who_is_away(db: AsyncSession, u: User, now: datetime) -> str:
    people = (await people_service.overview(db, u, now))["people"]
    lines = []
    for state, words in (("leave", "On leave"), ("half_day", "Half day"), ("absent", "Not in")):
        names = [p["name"] for p in people if p["state"] == state]
        if names:
            shown = ", ".join(names[:LIST_MAX])
            lines.append(f"{words} ({len(names)}): {shown}" + (", ..." if len(names) > LIST_MAX else ""))
    return "\n".join(lines) or "Nobody is marked away today."


async def ticket(db: AsyncSession, u: User, now: datetime, number: int) -> str:
    prefix = (await ticket_settings_service.get_settings(db))["prefix"]
    ticket_id = await db.scalar(select(Ticket.id).where(Ticket.number == number, Ticket.deleted_at.is_(None)))
    if ticket_id is None:
        return f"There is no ticket {prefix}{number}."
    t = await ticket_service.one(db, ticket_id)
    lines = [
        f"{t['label']} {t['title']}",
        f"Status: {t['status']}, {t['severity']}",
        f"Assigned to: {t['assignee']['name'] if t['assignee'] else 'nobody yet'}",
    ]
    if t["created_by"]:
        lines.append(f"Raised by: {t['created_by']['name']}, {_at(t['created_at'])}")
    if t["resolution_due"] and not t["done_at"]:
        lines.append(f"{'Was due' if t['resolution_due'] < now else 'Due'}: {_at(t['resolution_due'])}")
    about = " ".join((t["description"] or "").split())
    if about:
        lines.append(about[:ABOUT_MAX] + ("..." if len(about) > ABOUT_MAX else ""))
    return "\n".join(lines)
