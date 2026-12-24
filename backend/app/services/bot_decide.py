"""KJS Bot decides what waits for this person: a leave request, an approved leave to cancel, a punch correction, a
long meeting. One request per card, saved by the same service as its page.

Not here: file deletes (the file is gone for good) and days a leave balance does not cover (HR splits them on the
page). The reason someone gave for leave is never shown: this chat is no place to keep it."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import hm, local_day
from app.core.errors import AppError
from app.core.modules import visible
from app.core.permissions import effective_permissions
from app.models.leave import LeaveRequest
from app.models.meetings import Meeting
from app.models.user import User
from app.services import meeting_service
from app.services.attendance import regularization
from app.services.bot_action import Action, Ask, Card
from app.services.bot_parts import NAMES_MAX, Change, one_line
from app.services.leave import approval, changes, lists
from app.services.leave.common import dates

REASON_MAX = 255  # as the leave page has it
LEAVE_PAGE = "/employee/leave-approvals"
PUNCH_PAGE = "/admin/approvals"


class Decide(Change):
    approve: bool = Field(
        description="true = approve (a wish to cancel leave: it is cancelled), false = reject"
    )
    person: str = Field("", max_length=200, description="Whose request; empty if not said")
    what: Literal["", "leave", "punch", "meeting"] = Field("", description="Empty if not said")
    day: date | None = Field(None, description="A day the request is about; leave out if not said")
    reason: str = Field("", max_length=5000, description="Why, in the person's words; empty if not said")


@dataclass
class Waiting:
    what: str  # leave | punch | meeting
    id: int
    name: str
    first: date
    last: date
    label: str
    step: str = ""  # leave: manager | hr | cancel
    short: float = 0  # leave: days the balance does not cover
    notes: tuple = ()  # what its page also shows: rows of the card


async def _leaves(db: AsyncSession, u: User) -> list[Waiting]:
    out = []
    for r in await lists.for_approver(db, u):
        cancel = r["cancel_asked"] and r["can_decide_cancel"]
        if not (r["can_decide"] or cancel):
            continue
        req = await db.get(LeaveRequest, r["id"])
        step = "cancel" if cancel else r["stage"]
        short = (r.get("split") or {}).get("short", 0)
        notes = [("Working days", f"{r['working_days']:g}")]
        if short and not cancel:
            notes.append(("Balance", f"does not cover {short:g} of these days"))
        old = await db.get(LeaveRequest, r["replaces_id"]) if r["replaces_id"] and not cancel else None
        if (
            old and old.status == "approved"
        ):  # cancelled meanwhile: this is new leave, as usage.replaced sees it
            notes.append(("Replaces", f"the approved leave of {dates(old)}"))
        if not cancel and r["documents"]:
            notes.append(("Documents", f"{r['documents']}, to read on the Leave approvals page"))
        elif not cancel and r["needs_document"]:
            notes.append(("Documents", "none added, but this type needs one"))
        out.append(
            Waiting(
                "leave",
                req.id,
                r["user_name"],
                req.start_date,
                req.end_date,
                f"{'cancel ' if cancel else ''}{r['type_name']}, {dates(req)}",
                step,
                short if step == "hr" else 0,
                tuple(notes),
            )
        )
    return out


async def _punches(db: AsyncSession, u: User) -> list[Waiting]:
    if "attendance.manage" not in effective_permissions(u):
        return []
    rows = await regularization.list_regularizations(db, status="pending")
    return [
        Waiting(
            "punch",
            r["id"],
            r["user_name"],
            r["day"],
            r["day"],
            f"punch correction, {r['day']:%d %b %Y}: in {r['check_in']}, out {r['check_out'] or 'as it is'}",
            notes=(("Their reason", one_line(r["reason"])[:300]),),
        )
        for r in rows
        if r["user_id"] != u.id or u.role == "admin"
    ]


async def _meetings(db: AsyncSession, u: User) -> list[Waiting]:
    if not visible(u, "meetings"):
        return []
    q = (
        select(Meeting, User.name)
        .join(User, User.id == Meeting.user_id)
        .where(Meeting.approval == "pending", Meeting.user_id != u.id)
        .order_by(Meeting.started_at)
    )
    if u.role != "admin":
        q = q.where(User.reporting_to == u.id)
    out, now = [], datetime.now(timezone.utc)
    for m, name in (await db.execute(q.limit(300))).all():
        day = local_day(m.started_at)
        mins = int((meeting_service.counted_end(m, now) - m.started_at).total_seconds() // 60)
        took = f"{mins // 60} h {mins % 60} min" + ("" if m.ended_at else " so far, still running")
        label = f"meeting, {day:%d %b %Y} from {hm(m.started_at)}, {took}: {one_line(m.title)[:80]}"
        out.append(Waiting("meeting", m.id, name, day, day, label))
    return out


WHERE = {"leave": _leaves, "punch": _punches, "meeting": _meetings}


def _is(name: str, said: str) -> bool:
    """Every word said is the start of a word of the name."""
    return all(any(n.startswith(w) for n in name.casefold().split()) for w in said.casefold().split())


async def prepare_decide(db: AsyncSession, u: User, v: dict) -> Ask | Card:
    rows = [w for what, get in WHERE.items() if v["what"] in ("", what) for w in await get(db, u)]
    if not rows:
        return Ask("Nothing like that is waiting for you.", "Nothing is waiting for this person.")
    said = v["person"].replace("\x00", "").strip()
    if said:
        rows = [w for w in rows if w.name.casefold() == said.casefold()] or [
            w for w in rows if _is(w.name, said)
        ]
    if v["day"]:
        day = date.fromisoformat(v["day"])
        rows = [w for w in rows if w.first <= day <= w.last]
    if not rows:
        return Ask("No such request is waiting for you. Whose is it, and for which day?", "No such request.")
    if len(rows) > 1:
        kinds = list(dict.fromkeys(w.what for w in rows))
        if said and v["day"] and len({w.name for w in rows}) == 1:
            if len(kinds) > 1:
                return Ask(f"Which one: {', '.join(kinds)}?", "Asked which kind of request.")
            return Ask(
                f"There are {len(rows)} of these. Open the page to pick the right one.",
                "Several are alike: must be done on the page.",
            )
        which = "\n".join(f"{w.name}: {w.label}" for w in rows[:NAMES_MAX])
        more = "\n..." if len(rows) > NAMES_MAX else ""
        return Ask(
            f"Which one? Tell me the person, and the day if there are two:\n{which}{more}",
            "Several requests wait: asked whose and which day. One per card.",
        )
    w, yes = rows[0], v["approve"]
    if yes and w.short:
        return Ask(
            f"The balance does not cover {w.short:g} of these days. Open the Leave approvals page to say how they count.",
            "Must be done on the page: the leave balance is too low.",
        )
    reason = " ".join(v["reason"].replace("\x00", "").split())
    if len(reason) > REASON_MAX:
        return Ask(f"Keep the reason under {REASON_MAX} characters.", "Asked for a shorter reason.")
    if w.what == "leave" and (w.step == "cancel" or not yes) and len(reason) < 3:
        return Ask("Why? The person can read the reason.", "Asked for the reason.")
    card = [("From", w.name), ("Request", w.label)]
    card += w.notes
    if w.step == "manager" and yes:
        card.append(("Then", "HR decides next."))
    if w.step == "cancel":
        card.append(("Then", "The leave is cancelled." if yes else "The leave stays."))
    if w.what == "meeting" and not yes:
        card.append(("Then", "Only the time up to the approval mark counts as a meeting."))
    # Where the page has no place for a reason, the card does not promise one
    keeps = w.what == "meeting" or (w.what == "leave" and (w.step == "cancel" or not yes))
    if reason:
        card.append(
            ("Reason", reason if keeps else "Not saved and not sent: there is no place for one here.")
        )
    values = {"what": w.what, "id": w.id, "step": w.step, "approve": yes, "reason": reason if keeps else ""}
    return Card("Approve this request?" if yes else "Reject this request?", card, values)


async def save_decide(db: AsyncSession, u: User, v: dict) -> tuple[str, str]:
    yes, reason = v["approve"], v["reason"]
    said = "Approved." if yes else "Rejected."
    if v["what"] == "punch":
        if "attendance.manage" not in effective_permissions(u):  # its page checks this in the route
            raise AppError(403, "forbidden", "You may not decide punch corrections.")
        await regularization.decide(db, u, v["id"], yes)
        return said, PUNCH_PAGE
    if v["what"] == "meeting":
        if not visible(u, "meetings"):
            raise AppError(404, "module_off", "Meetings are switched off.")
        await meeting_service.decide(db, u, v["id"], "approved" if yes else "rejected", reason)
        return said, meeting_service.PAGE
    if v["step"] == "cancel":
        # HR may also cancel leave nobody asked to cancel: not what this card said
        req = await db.scalar(select(LeaveRequest).where(LeaveRequest.id == v["id"]).with_for_update())
        if req is None or req.cancel_asked_at is None:
            raise AppError(409, "already_decided", "This was decided already.")
        await changes.decide_cancel(db, u, v["id"], yes, reason)
        return said, LEAVE_PAGE
    await approval.decide_leave(db, u, v["id"], yes, reason or None, v["step"])
    return said, LEAVE_PAGE


DECIDE: dict[str, Action] = {
    "decide_request": Action(
        "Prepares approving or rejecting one request of someone else that waits for this person: leave, a wish to "
        "cancel leave, a punch correction or a long meeting",
        area="attendance",
        takes=Decide,
        prepare=prepare_decide,
        save=save_decide,
        # Not `again`: "no, reject it" after Confirm would find another request that waits, and decide that one
    ),
}
