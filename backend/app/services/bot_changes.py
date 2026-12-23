"""The changes KJS Bot can prepare: raise a ticket, comment on one, ask for leave, and those of bot_work.py, bot_decide.py and bot_office.py. Each is saved by the same service as
its page, so the same checks and the same bells apply. prepare() saves nothing."""

from datetime import date
from typing import Literal

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.modules import visible
from app.models.ticket import Ticket
from app.models.user import User
from app.services import leave_service, ticket_comment_service, ticket_service, ticket_settings_service
from app.services.bot_action import Action, Ask, Card
from app.services.bot_decide import DECIDE
from app.services.bot_office import OFFICE
from app.services.bot_parts import LISTS, Change, _key, _person, _ticket_words, one_line
from app.services.bot_work import WORK
from app.services.calendar_service import CalendarService, holiday_set
from app.services.leave import usage
from app.services.leave.common import check_dates

TITLE_MAX, REASON_MAX = 200, 500  # as the pages have them


class RaiseTicket(Change):
    title: str = Field(max_length=5000, description="Short title in the person's words, at least 3 words")
    description: str = Field(
        max_length=20000, description="What they said about it, nothing invented; empty if nothing"
    )
    severity: str = Field(max_length=200)
    type: str = Field(max_length=200)
    project: str = Field(max_length=200)
    assignee: str = Field(
        "",
        max_length=200,
        description="Only if they said who should do it: that name, or 'me' for themselves. Else empty",
    )


class AddComment(Change):
    number: int = Field(ge=1, le=2_000_000_000, description="The ticket's number, without letters")
    comment: str = Field(max_length=20000, description="The comment, in the person's words")


class AskLeave(Change):
    leave_type: str = Field(max_length=200)
    first_day: date
    last_day: date
    reason: str = Field("", max_length=5000, description="The reason the person gave; empty if none")
    half_day: Literal["no", "first_half", "second_half"] = "no"


# ---------- Tickets ----------


async def prepare_ticket(db: AsyncSession, u: User, v: dict) -> Ask | Card:
    s = await ticket_settings_service.get_settings(db)
    keys = {}
    for k, name in LISTS.items():
        keys[k] = _key(s, name, v[k])
        if keys[k] is None:
            words = (await _ticket_words(db, u))[k]
            return Ask(f"Which {k}: {', '.join(words)}?", f"Asked which {k}.")
    try:
        title = ticket_service.title_ok(" ".join(v["title"].replace("\x00", "").split()))
        about = ticket_service.description_ok(v["description"].replace("\x00", "").strip())
    except ValueError as e:
        return Ask(f"{e} Tell me a little more about it.", f"Asked for more: {e}")
    if len(title) > TITLE_MAX:
        return Ask(
            f"Keep the title under {TITLE_MAX} characters. What should it be?", "Asked for a shorter title."
        )
    who = await _person(db, u, v["assignee"])
    if isinstance(who, Ask):
        return who
    shown = {k: s["terms"].get(key, key) for k, key in keys.items()}
    return Card(
        "Raise this ticket?",
        [
            ("Title", title),
            ("Description", about),
            ("Severity", shown["severity"]),
            ("Type", shown["type"]),
            ("Project", shown["project"]),
            ("Assigned to", who.name if who else "nobody yet"),
        ],
        {"title": title, "description": about, "severity": keys["severity"], "kind": keys["type"]}
        | {"project": keys["project"], "assignee_id": who.id if who else None},
    )


async def save_ticket(db: AsyncSession, u: User, v: dict) -> tuple[str, str]:
    t = await ticket_service.create_ticket(db, u, **v)
    return f"Raised as {t['label']}.", ticket_service.link(t["id"])


def _comments_open(settings: dict) -> None:
    if "comments" in (t.casefold() for t in settings["hidden_tabs"]):  # nobody could read it on the ticket
        raise AppError(409, "comments_hidden", "Comments are switched off in the ticket settings.")


async def prepare_comment(db: AsyncSession, u: User, v: dict) -> Ask | Card:
    s = await ticket_settings_service.get_settings(db)
    _comments_open(s)
    prefix = s["prefix"]
    t = await db.scalar(select(Ticket).where(Ticket.number == v["number"], Ticket.deleted_at.is_(None)))
    if t is None:
        return Ask(f"There is no ticket {prefix}{v['number']}.", "There is no ticket with this number.")
    text = ticket_comment_service._clean_body(v["comment"])
    rows = [("Ticket", f"{prefix}{t.number} {one_line(ticket_service.bell_name(t))}"), ("Comment", text)]
    if "@" in text:
        rows.append(
            ("Note", "An @name gets no notification from here. Write it on the ticket's page for that.")
        )
    return Card(
        "Add this comment?",
        rows,
        {"ticket_id": t.id, "body": text},
    )


async def save_comment(db: AsyncSession, u: User, v: dict) -> tuple[str, str]:
    _comments_open(await ticket_settings_service.get_settings(db))
    await ticket_comment_service.add_comment(db, u, v["ticket_id"], v["body"], [])
    return "Comment added.", ticket_service.link(v["ticket_id"])


# ---------- Leave ----------
HALF = {"first_half": "first half", "second_half": "second half"}


async def _leave_words(db: AsyncSession, u: User) -> dict[str, list[str]]:
    return {"leave_type": [t["name"] for t in await leave_service.types_for(db, u)]}


async def prepare_leave(db: AsyncSession, u: User, v: dict) -> Ask | Card:
    types = await leave_service.types_for(db, u)
    said = v["leave_type"].strip().casefold()
    kind = next((t for t in types if said in (t["name"].casefold(), t["code"].casefold())), None)
    if kind is None:
        return Ask(f"Which leave: {', '.join(t['name'] for t in types)}?", "Asked which leave type.")
    first, last = date.fromisoformat(v["first_day"]), date.fromisoformat(v["last_day"])
    half = v["half_day"] != "no"
    check_dates(first, last)
    if half and first != last:
        return Ask("A half day is for one day only. Which day?", "Asked which day for the half day.")
    await leave_service._check_type(db, u, kind["code"], first, half)
    days = CalendarService.working_days_between(first, last, await holiday_set(db, first.year, last.year))
    if days == 0:
        return Ask(
            "Those days are holidays or Sundays already. Which days do you mean?", "Asked for other days."
        )
    reason = v["reason"].replace("\x00", "").strip()
    if len(reason) < 3:
        return Ask("What is the reason? Your manager and HR see it.", "Asked for the reason.")
    if len(reason) > REASON_MAX:
        return Ask(f"Keep the reason under {REASON_MAX} characters.", "Asked for a shorter reason.")
    when = f"{first:%a %d %b %Y}" + (f" to {last:%a %d %b %Y}" if last != first else "")
    rows = [
        ("Leave", kind["name"]),
        ("When", when + (f", {HALF[v['half_day']]}" if half else "")),
        ("Working days", "0.5" if half else str(days)),
        ("Reason", reason),
    ]
    # Balances are their own area: hidden (HR still sets them up) means not told here either
    short = (await usage.check(db, u, kind["code"], first, last, half))["short"] if visible(u, "leave") else 0
    if short:
        rows.append(("Note", f"Your balance does not cover {short:g} of these days. HR decides about them."))
    if kind["needs_document"]:
        rows.append(("Note", "This leave needs a document. Add it on the Attendance page afterwards."))
    return Card(
        "Ask for this leave?",
        rows,
        {"leave_type": kind["code"], "start_date": first.isoformat(), "end_date": last.isoformat()}
        | {"reason": reason, "is_half_day": half, "half_day_session": v["half_day"] if half else None},
    )


async def save_leave(db: AsyncSession, u: User, v: dict) -> tuple[str, str]:
    dates = {k: date.fromisoformat(v[k]) for k in ("start_date", "end_date")}
    out = await leave_service.request_leave(db, u, **(v | dates))
    return f"Sent. It waits for {out['waiting_for']}." if out[
        "waiting_for"
    ] else "Sent.", "/employee/attendance"


CHANGES: dict[str, Action] = {
    "raise_ticket": Action(
        "Prepares a new ticket (a task, a problem, a request). Pick the closest severity, type and project yourself. "
        "Also when they want to be shown how: the card has a Show me button that fills the real form step by step",
        area="tickets",
        takes=RaiseTicket,
        prepare=prepare_ticket,
        save=save_ticket,
        words=_ticket_words,
        guided=True,
    ),
    "comment_on_ticket": Action(
        "Prepares a comment on a ticket",
        area="tickets",
        takes=AddComment,
        prepare=prepare_comment,
        save=save_comment,
    ),
    "ask_leave": Action(
        "Prepares a leave request of the person themselves",
        area="attendance",
        takes=AskLeave,
        prepare=prepare_leave,
        save=save_leave,
        words=_leave_words,
    ),
    **WORK,
    **DECIDE,
    **OFFICE,
}


async def prepared(db: AsyncSession, u: User, name: str, values: dict) -> Ask | Card:
    """The card, or a question. A rule of the page that says no (AppError) is told in its own words."""
    try:
        return await CHANGES[name].prepare(db, u, values)
    except AppError as e:
        return Ask(e.message, "The portal refused it; the person was told why.")
