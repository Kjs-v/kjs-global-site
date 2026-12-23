"""Everyday work KJS Bot can prepare: change a ticket, work on a lead, cancel your own leave. Each is saved by the same
service as its page. One thing per card for a lead: its services save on their own, so half of a card could be saved."""

from datetime import date
from typing import Literal

from pydantic import Field
from sqlalchemy import case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.errors import AppError
from app.core.outcomes import OUTCOMES
from app.models.lead import Lead
from app.models.leave import LeaveRequest
from app.models.ticket import Ticket
from app.models.user import User
from app.services import ticket_change_service, ticket_service, ticket_settings_service
from app.services.bot_action import Action, Ask, Card
from app.services.bot_parts import NAMES_MAX, Change, _key, _person, one_line
from app.services.leads import work
from app.services.leads._common import _visible
from app.services.leave import changes as leave_changes
from app.services.leave.common import dates

NOTE_MAX = 2000  # as the lead page has it
OUTCOME = {o["label"]: o["key"] for o in OUTCOMES if o["key"] != "call_back"}  # as the lead page offers them
CHANGED = "It was changed by someone meanwhile. Ask me again."


# ---------- Tickets ----------
class ChangeTicket(Change):
    number: int = Field(ge=1, le=2_000_000_000, description="The ticket's number, without letters")
    status: str = Field("", max_length=200, description="Only if it should change")
    severity: str = Field("", max_length=200, description="Only if it should change")
    assignee: str = Field(
        "", max_length=200, description="Only if it should change: a name, 'me' (take it), or 'nobody'"
    )
    reason: str = Field("", max_length=5000, description="Why, in the person's words; empty if not said")


LISTS = {"status": "statuses", "severity": "severities"}


async def _ticket_words(db: AsyncSession, u: User) -> dict[str, list[str]]:
    s = await ticket_settings_service.get_settings(db)
    return {
        k: list(dict.fromkeys(s["terms"].get(x["key"], x["key"]) for x in s[name]))
        for k, name in LISTS.items()
    }


async def prepare_ticket_change(db: AsyncSession, u: User, v: dict) -> Ask | Card:
    s = await ticket_settings_service.get_settings(db)
    t = await db.scalar(select(Ticket).where(Ticket.number == v["number"], Ticket.deleted_at.is_(None)))
    if t is None:
        return Ask(f"There is no ticket {s['prefix']}{v['number']}.", "There is no ticket with this number.")

    def shown(key: str) -> str:
        return s["terms"].get(key, key)

    rows, new = [("Ticket", f"{s['prefix']}{t.number} {one_line(ticket_service.bell_name(t))}")], {}
    for k, name in LISTS.items():
        if not v[k].strip():
            continue
        key = _key(s, name, v[k])
        if key is None:
            return Ask(f"Which {k}: {', '.join((await _ticket_words(db, u))[k])}?", f"Asked which {k}.")
        if key != getattr(t, k):
            new[k] = key
            rows.append((k.capitalize(), f"{shown(getattr(t, k))} -> {shown(key)}"))
    done = ticket_service._done_keys(s)
    if t.status in done and new.get("status", t.status) not in done:
        if not ticket_change_service.may_reopen(u, t):
            return Ask("Only the person who raised it or an admin can reopen a ticket.", "May not reopen it.")
    if v["assignee"].strip():
        nobody = v["assignee"].strip().casefold() in ("nobody", "no one", "none")
        who = None if nobody else await _person(db, u, v["assignee"])
        if isinstance(who, Ask):
            return who
        if (who.id if who else None) != t.assignee_id:
            new["assignee_id"] = who.id if who else None
            now = await db.get(User, t.assignee_id) if t.assignee_id else None
            rows.append(
                ("Assigned to", f"{now.name if now else 'nobody'} -> {who.name if who else 'nobody'}")
            )
    if not new:
        if not any(v[k].strip() for k in ("status", "severity", "assignee")):
            return Ask(
                "What should change: the status, the severity or who has it?", "Asked what should change."
            )
        return Ask("It is like that already. Nothing to change.", "It was like that already.")
    if not v["reason"].strip():
        return Ask("Why? The reason shows in the ticket's Activity.", "Asked for the reason.")
    reason = ticket_change_service.check_reason(v["reason"])
    rows.append(("Reason", reason))
    was = {k: getattr(t, k) for k in new}
    return Card("Change this ticket?", rows, {"ticket_id": t.id, "new": new, "was": was, "reason": reason})


async def save_ticket_change(db: AsyncSession, u: User, v: dict) -> tuple[str, str]:
    await ticket_settings_service.get_settings(db, share=True)  # the same lock order as update_ticket
    t = await ticket_service.get_ticket(db, v["ticket_id"], lock=True)
    if any(getattr(t, k) != was for k, was in v["was"].items()):  # the card said "from ... to ..."
        raise AppError(409, "changed_meanwhile", CHANGED)
    new = dict(v["new"])
    extra = {"assignee": new.pop("assignee_id")} if "assignee_id" in new else {}
    await ticket_change_service.update_ticket(db, u, t.id, reason=v["reason"], changes=new, **extra)
    return "Changed.", ticket_service.link(v["ticket_id"])


# ---------- Leads ----------
class ChangeLead(Change):
    lead: str = Field(max_length=200, description="The buyer's or company's name, or the lead's number")
    note: str = Field("", max_length=20000, description="A note to add, in the person's words")
    kind: str = Field("note", max_length=20, description="What the note is about")
    status: str = Field("", max_length=20, description="Only if it should change")
    outcome: str = Field("", max_length=60, description="How it ended, when closing")
    hand_to: str = Field("", max_length=200, description="The colleague who should get the lead")


YOURS = ("Note", "Nobody has this lead yet: it becomes yours, with this buyer's other free enquiries.")
KINDS = {"note": "Note", "call": "Call", "email": "Email"}
STATUSES = ("contacted", "closed")


async def _lead_words(db: AsyncSession, u: User) -> dict[str, list[str]]:
    return {"kind": list(KINDS), "status": list(STATUSES), "outcome": list(OUTCOME)}


def _name(lead: Lead) -> str:
    """Not display_name: without a name that falls back to the email or the phone's last digits."""
    return f"#{lead.id} " + (
        ", ".join(x for x in (lead.name.strip(), lead.company.strip()) if x) or "(no name)"
    )


async def _lead(db: AsyncSession, u: User, said: str) -> Lead | Ask:
    """Among the leads this person may see. Several: they choose by number."""
    want = " ".join(said.replace("\x00", "").split()).lstrip("#")
    if not want:
        return Ask("Which lead? Tell me the buyer's name, or its number.", "Asked which lead.")
    q = _visible(select(Lead), u)
    if want.isascii() and want.isdigit():
        found = (await db.scalars(q.where(Lead.id == int(want)))).all() if int(want) < 2**31 else []
    else:
        q = q.where(
            or_(Lead.name.icontains(want, autoescape=True), Lead.company.icontains(want, autoescape=True))
        )
        order = (case((Lead.status == "closed", 1), else_=0), Lead.id.desc())
        found = (await db.scalars(q.order_by(*order).limit(NAMES_MAX + 1))).all()
    if not found:
        return Ask(f"I can't find a lead {want[:60]} among yours. Which one is it?", "Lead not found.")
    if len(found) > 1:
        lines = "\n".join(f"{_name(x)} ({x.status})" for x in found[:NAMES_MAX])
        more = "\n..." if len(found) > NAMES_MAX else ""
        return Ask(
            f"Which one? Tell me its number:\n{lines}{more}", "Several leads match: asked for the number."
        )
    return found[0]


async def prepare_lead(db: AsyncSession, u: User, v: dict) -> Ask | Card:
    note, status, hand_to = (v[k].replace("\x00", "").strip() for k in ("note", "status", "hand_to"))
    if v["outcome"].strip() and not status:
        status = "closed"
    asked = [x for x in (note, status, hand_to) if x]
    if not asked:
        return Ask("What should I do: add a note, change its status, or hand it over?", "Asked what to do.")
    lead = await _lead(db, u, v["lead"])
    if isinstance(lead, Ask):
        return lead
    if len(asked) > 1:
        return Ask(
            "One thing per card for a lead. Which first: the note, the status or the hand-over?",
            "Asked which to do first: note, status and hand-over are separate cards.",
        )
    rows, values, was = [("Lead", _name(lead))], {"lead_id": lead.id}, [lead.status, lead.assigned_to]
    if note:
        kind = v["kind"].strip().casefold()
        kind = kind if kind in KINDS else "note"
        if len(note) > NOTE_MAX:
            return Ask(f"Keep the note under {NOTE_MAX} characters.", "Asked for a shorter note.")
        rows.append((KINDS[kind], note))
        if kind != "note" and lead.status == "new":
            rows.append(("Status", "new -> contacted"))
            if lead.assigned_to is None:
                rows.append(YOURS)
        return Card("Add this to the lead?", rows, values | {"note": note, "kind": kind, "was": was})
    if hand_to:
        who = await _person(db, u, hand_to)
        if isinstance(who, Ask):
            return who
        if who.id == lead.assigned_to:
            return Ask(f"{who.name} has it already.", "That person has it already.")
        now = await db.get(User, lead.assigned_to) if lead.assigned_to else None
        rows += [
            ("Moves", f"{now.name if now else 'nobody'} -> {who.name}"),
            ("Note", "This buyer's other open enquiries that you may move go along."),
        ]
        return Card("Hand over this lead?", rows, values | {"to": who.id, "was": lead.assigned_to})
    status = status.casefold()
    if status not in STATUSES:
        return Ask("Which status: contacted or closed?", "Asked which status.")
    if status == lead.status:
        return Ask(f"This lead is already {status}.", "It has this status already.")
    outcome = next(
        (k for label, k in OUTCOME.items() if label.casefold() == v["outcome"].strip().casefold()), ""
    )
    if status == "closed" and not outcome:
        return Ask(f"How did it end: {', '.join(OUTCOME)}?", "Asked for the outcome.")
    rows.append(("Status", f"{lead.status} -> {status}"))
    if status == "closed":
        rows.append(("Outcome", next(label for label, k in OUTCOME.items() if k == outcome)))
    if lead.assigned_to is None:
        rows.append(("Note", "Nobody has this lead yet: it becomes yours.") if status == "closed" else YOURS)
    new = {"status": status, "outcome": outcome if status == "closed" else "", "was": was}
    return Card("Change this lead?", rows, values | new)


async def save_lead(db: AsyncSession, u: User, v: dict) -> tuple[str, str]:
    lead_id, link = v["lead_id"], f"/employee/contacts/{v['lead_id']}"
    if "to" in v:
        await work.assign(db, u, lead_id, v["to"], held_by=v["was"])
        return "Handed over.", ""  # it may not be theirs to open any more
    lead = await work._lead_for(db, u, lead_id, lock=True)
    # The card told the status and whose lead it is. A plain note changes neither
    if v.get("kind") != "note" and [lead.status, lead.assigned_to] != v["was"]:
        raise AppError(409, "changed_meanwhile", CHANGED)
    if "note" in v:
        await work.add_note(db, u, lead_id, v["kind"], v["note"])
        return "Added to the lead.", link
    await work.set_status(db, u, lead_id, v["status"], v["outcome"])
    return "Changed.", link


# ---------- Leave ----------
class CancelLeave(Change):
    day: date | None = Field(None, description="Any day of the leave to cancel; leave out if not said")
    which: Literal["", "pending", "approved"] = Field("", description="Only if they said waiting or approved")


async def prepare_cancel(db: AsyncSession, u: User, v: dict) -> Ask | Card:
    q = select(LeaveRequest).where(
        LeaveRequest.user_id == u.id,
        LeaveRequest.status.in_(("pending", "approved")),
        LeaveRequest.cancel_asked_at.is_(None),
        LeaveRequest.end_date >= today_local(),
    )
    if v["day"]:
        day = date.fromisoformat(v["day"])
        q = q.where(LeaveRequest.start_date <= day, LeaveRequest.end_date >= day)
    if v["which"]:
        q = q.where(LeaveRequest.status == v["which"])
    found = (await db.scalars(q.order_by(LeaveRequest.start_date).limit(NAMES_MAX + 1))).all()
    if not found:
        return Ask("I can't find coming leave of yours to cancel. See the Attendance page.", "No such leave.")
    if len(found) > 1:
        which = "\n".join(f"{dates(x)} ({x.status})" for x in found[:NAMES_MAX])
        return Ask(
            f"Which one? Tell me a day of it, and if it is pending or approved:\n{which}",
            "Several leaves: asked for a day of it.",
        )
    req = found[0]
    what = (
        "It is approved: HR is asked to cancel it."
        if req.status == "approved"
        else "At once: it still waits."
    )
    return Card("Cancel your own leave?", [("Leave", dates(req)), ("Note", what)], {"leave_id": req.id})


async def save_cancel(db: AsyncSession, u: User, v: dict) -> tuple[str, str]:
    await leave_changes.cancel(db, u, v["leave_id"])
    status = await db.scalar(select(LeaveRequest.status).where(LeaveRequest.id == v["leave_id"]))
    note = "Leave cancelled." if status == "cancelled" else "Sent to HR. The leave stays until they decide."
    return note, "/employee/attendance"


WORK: dict[str, Action] = {
    "change_ticket": Action(
        "Prepares a change of a ticket: its status, severity or who has it",
        area="tickets",
        takes=ChangeTicket,
        prepare=prepare_ticket_change,
        save=save_ticket_change,
        words=_ticket_words,
        again=lambda v: True,
    ),
    "change_lead": Action(
        "Prepares one thing on a sales lead: a note, a new status, or handing it to a colleague",
        permission="leads.view",
        takes=ChangeLead,
        prepare=prepare_lead,
        save=save_lead,
        words=_lead_words,
        again=lambda v: not v["note"].strip(),
    ),
    "cancel_leave": Action(
        "Prepares cancelling the person's own leave",
        area="attendance",
        takes=CancelLeave,
        prepare=prepare_cancel,
        save=save_cancel,
        again=lambda v: True,
    ),
}
