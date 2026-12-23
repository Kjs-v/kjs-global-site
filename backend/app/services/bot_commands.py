"""KJS Bot commands (mine.md, B5): typed in your own bot chat, answered by KJS Bot. No AI: a fixed list, each answer
from the same data (and the same who-may-see rules) as its page. Anything else goes to the AI (bot_ai.py) when it is on
for this person, else it gets "Try /help".

/help     the list
/today    your shift, punch-in time, hours so far, tickets due by tonight, new leads
/leaves   leave taken this year (approved, working days), requests waiting, the next approved leave
/tickets  your open tickets (up to LIST_MAX), late ones marked
/leads    your new leads (up to LIST_MAX)
/hours    hours worked this week, day by day
/preference, /memory, /forget    what the bot keeps about you (bot_memory.py)

Both messages are saved (yours, then KJS Bot's answer) and pushed live; the answer is never unread for you.
Called by chat_messages.send_message for a chat of kind "bot".
"""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day, to_utc, tz
from app.core.modules import require_visible, visible
from app.core.permissions import effective_permissions
from app.core.rate_limit import chat_send_limiter
from app.models.attendance import Attendance
from app.models.chat import ChatChannel, ChatMember, ChatMessage
from app.models.lead import Lead
from app.models.leave import LeaveRequest
from app.models.shift import Shift
from app.models.ticket import Ticket
from app.models.user import User
from app.services import attendance_service, bot_memory, ticket_service, ticket_settings_service
from app.services.calendar_service import CalendarService, holiday_set
from app.services.chat_service import _push
from app.services.monitoring_link.shift_math import _shift_end, _shift_start

LIST_MAX = 10
HELP = (
    "Commands:\n"
    "/today: your shift, hours so far, what is due\n"
    "/leaves: leave taken this year and requests waiting\n"
    "/tickets: your open tickets\n"
    "/leads: your new leads\n"
    "/hours: hours worked this week\n"
    "/preference: I do it for you, or show you how\n"
    "/memory: what I remember about you (/forget 1 removes one)"
)
NOT_FOR_YOU = "That part of the portal isn't open for you."


def _hm(at: datetime) -> str:
    return at.astimezone(tz()).strftime("%H:%M")


async def _open_tickets(db: AsyncSession, u: User, now: datetime) -> tuple[list[tuple], str]:
    """[(ticket, deadline or None)] open with this person as the assignee, soonest first; and the number prefix."""
    settings = await ticket_settings_service.get_settings(db)
    done = ticket_service._done_keys(settings)
    due = ticket_service._due(settings, "resolve_hours", now)
    q = select(Ticket, due).where(Ticket.assignee_id == u.id, Ticket.deleted_at.is_(None))
    if done:
        q = q.where(Ticket.status.not_in(done))
    rows = (await db.execute(q.order_by(due.asc().nulls_last(), Ticket.id))).all()
    hours = ticket_service._hours(settings, "resolve_hours")
    # A deadline only for a severity with resolve hours and a ticket not on hold (its clock isn't running), as the
    # daily summary counts it: without one a ticket is never "late" or "due"
    return [(t, d if t.severity in hours and t.sla_paused_at is None else None) for t, d in rows], settings[
        "prefix"
    ]


async def _today(db: AsyncSession, u: User, now: datetime) -> str:
    lines = []
    if visible(u, "attendance"):
        day = local_day(now)
        shift = await db.get(Shift, u.shift_id) if u.shift_id else None
        lines.append(f"Shift: {_hm(_shift_start(day, shift))} to {_hm(_shift_end(day, shift))}")
        t = await attendance_service.today(db, u, now=now)
        lines.append(f"Punched in: {t['check_in']}" if t.get("check_in") else "Not punched in yet")
        lines.append(f"Worked so far: {t['hours']:g} h")
    if visible(u, "tickets"):
        tonight = to_utc(local_day(now) + timedelta(days=1), "00:00")
        rows, _ = await _open_tickets(db, u, now)
        due = [d for _, d in rows if d is not None and d <= tonight]
        if due:
            lines.append(f"Tickets due by tonight: {len(due)}")
    if "leads.view" in effective_permissions(u):
        n = await db.scalar(select(func.count()).where(Lead.assigned_to == u.id, Lead.status == "new"))
        if n:
            lines.append(f"New leads: {n}")
    return "\n".join(lines) or "Nothing for today."


async def _leaves(db: AsyncSession, u: User, now: datetime) -> str:
    if not visible(u, "attendance"):
        return NOT_FOR_YOU
    today = local_day(now)
    start = date(today.year, 1, 1)
    rows = (
        await db.scalars(
            select(LeaveRequest)
            .where(LeaveRequest.user_id == u.id, LeaveRequest.end_date >= start)
            .order_by(LeaveRequest.start_date)
        )
    ).all()
    holidays = await holiday_set(db, today.year, today.year + 1)
    taken = 0.0
    for r in rows:
        if r.status == "approved" and r.start_date <= today:
            days = CalendarService.working_days_between(
                max(r.start_date, start), min(r.end_date, today), holidays
            )
            taken += 0.5 if r.is_half_day else days
    lines = [f"Leave taken this year: {taken:g} working days"]
    waiting = [r for r in rows if r.status == "pending"]
    if waiting:
        lines.append(f"Waiting for approval: {len(waiting)}")
    nxt = next((r for r in rows if r.status == "approved" and r.start_date > today), None)
    if nxt:
        lines.append(f"Next leave: {nxt.start_date:%d %b} to {nxt.end_date:%d %b}")
    return "\n".join(lines)


async def _tickets(db: AsyncSession, u: User, now: datetime) -> str:
    if not visible(u, "tickets"):
        return NOT_FOR_YOU
    rows, prefix = await _open_tickets(db, u, now)
    if not rows:
        return "No open tickets on you."
    lines = [f"Open tickets on you: {len(rows)}"]
    for t, deadline in rows[:LIST_MAX]:
        when = (
            ""
            if deadline is None
            else " (late)"
            if deadline < now
            else f" (due {deadline.astimezone(tz()):%d %b %H:%M})"
        )
        lines.append(f"{prefix}{t.number} {ticket_service.bell_name(t)}{when}")
    if len(rows) > LIST_MAX:
        lines.append(f"+{len(rows) - LIST_MAX} more on the Tasks page")
    return "\n".join(lines)


async def _leads(db: AsyncSession, u: User, now: datetime) -> str:
    if "leads.view" not in effective_permissions(u):
        return NOT_FOR_YOU
    rows = (
        await db.scalars(
            select(Lead).where(Lead.assigned_to == u.id, Lead.status == "new").order_by(Lead.id.desc())
        )
    ).all()
    if not rows:
        return "No new leads on you."
    lines = [f"New leads on you: {len(rows)}"]
    lines += [
        lead.display_name
        + (f" ({lead.company})" if lead.company and lead.company != lead.display_name else "")
        for lead in rows[:LIST_MAX]
    ]
    if len(rows) > LIST_MAX:
        lines.append(f"+{len(rows) - LIST_MAX} more on the Leads page")
    return "\n".join(lines)


async def _hours(db: AsyncSession, u: User, now: datetime) -> str:
    if not visible(u, "attendance"):
        return NOT_FOR_YOU
    today = local_day(now)
    monday = today - timedelta(days=today.weekday())
    rows = (
        await db.scalars(
            select(Attendance).where(
                Attendance.user_id == u.id, Attendance.day >= monday, Attendance.day < today
            )
        )
    ).all()
    per_day = {a.day: attendance_service.hours(a) for a in rows}
    per_day[today] = (await attendance_service.today(db, u, now=now))["hours"]
    lines = [
        f"{d:%a} {per_day.get(d, 0):g} h"
        for d in (monday + timedelta(days=i) for i in range((today - monday).days + 1))
    ]
    return "Hours this week:\n" + "\n".join(lines) + f"\nTotal: {sum(per_day.values()):g} h"


COMMANDS = {
    "/help": None,
    "/today": _today,
    "/leaves": _leaves,
    "/tickets": _tickets,
    "/leads": _leads,
    "/hours": _hours,
}


async def answer(db: AsyncSession, u: User, text: str, now: datetime | None = None) -> str:
    """KJS Bot's answer to what was typed."""
    now = now or datetime.now(timezone.utc)
    word, _, rest = " ".join(text.split()).partition(" ")
    word = word.lower()
    if word in bot_memory.COMMANDS:
        return await bot_memory.command(db, u, now, word, rest)
    if word not in COMMANDS:
        return "I only know a few commands. Try /help"
    fn = COMMANDS[word]
    return HELP if fn is None else await fn(db, u, now)


async def ask(db: AsyncSession, user: User, ch: ChatChannel, me: ChatMember, body: str) -> dict:
    """Your message in your bot chat, and KJS Bot's answer straight after it."""
    from app.services import bot_ai, bot_cards  # here: they import this file
    from app.services.bot_service import message_out
    from app.services.chat_messages import _clean_body, _msg_out

    require_visible(
        user, "bot"
    )  # switched off (or admins only): the bot doesn't answer, like any hidden area
    body = _clean_body(body)
    chat_send_limiter.check(
        f"user:{user.id}", "You're sending messages too fast. Wait a moment and try again."
    )
    now = datetime.now(timezone.utc)
    mine = ChatMessage(channel_id=ch.id, sender_id=user.id, body=body, created_at=now)
    db.add(mine)
    await db.flush()
    out = _msg_out(mine, user.name)
    with_ai = not body.startswith("/") and bot_ai.ready(user)
    if with_ai:
        # The AI takes seconds: the question is saved and shown first, and no database connection waits for it
        me.last_read_message_id = mine.id
        await db.commit()
        await _push(db, ch.id, {"type": "message.new", "message": out})
        await db.commit()  # _push reads the members: that connection goes back too
        text, meta = await bot_ai.reply(user.id, ch.id, mine.id, body, now)
        at = datetime.now(timezone.utc)
    else:
        text, meta = await answer(db, user, body, now), {"kind": "bot.answer"}
        at = now + timedelta(milliseconds=1)
        if text == HELP and bot_ai.ready(user):
            text += "\nOr just ask in your own words."
    reply = ChatMessage(channel_id=ch.id, sender_id=None, body=text, created_at=at, meta=meta)
    db.add(reply)
    await db.flush()
    me.last_read_message_id = reply.id  # an answer to you is never unread
    older = await bot_cards.replace_older(db, ch.id, reply) if "card" in meta else []
    await db.commit()
    for m in older:
        await _push(db, ch.id, {"type": "message.edited", "message": message_out(m)})
    if not with_ai:
        await _push(db, ch.id, {"type": "message.new", "message": out})
    await _push(db, ch.id, {"type": "message.new", "message": message_out(reply)})
    return out
