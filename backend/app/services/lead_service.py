"""Leads: working a lead (tasks, status, notes, hand-over), giving a switched-off person's leads back, and the
numbers for the admin overview. Capture, import and reading are in app.services.leads.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.models.lead import Lead, LeadNote
from app.models.task import Task
from app.models.user import User
from app.services import (
    audit_service,
    lead_person_service,
    notification_service,
    task_service,
    ticket_service,
)
from app.services.leads._common import _can_see_all, _lead_for
from app.services.leads.listing import group_contacts


async def lead_tasks(db: AsyncSession, user: User, lead_id: int) -> list[dict]:
    """Tasks made from this lead (anyone's: whoever may see the lead sees what is planned on it)."""
    await _lead_for(db, user, lead_id)
    rows = (
        await db.scalars(
            select(Task)
            .where(Task.source == "lead", Task.source_ref == f"lead:{lead_id}")
            .order_by(Task.status == "done", Task.due_at.is_(None), Task.due_at, Task.id.desc())
        )
    ).all()
    names = dict((await db.execute(select(User.id, User.name))).all())
    now = datetime.now(timezone.utc)
    return [task_service.task_out(t, names, now) for t in rows]


async def add_lead_task(
    db: AsyncSession, user: User, lead_id: int, title: str, notes: str, due_at: datetime | None
) -> dict:
    """A to-do on this lead, for me: a ticket now (Tasks & Track is the ticket list). The due date has no place
    on a ticket: it goes in the text. Only the lead number, never its customer's details (everyone sees tickets)."""
    lead = await _lead_for(db, user, lead_id, lock=True)
    when = f" Due {due_at:%d %b %Y %H:%M} UTC." if due_at else ""
    t = await ticket_service.work_ticket(
        db,
        user,
        title=title,
        description=f"{notes.strip()}\n\nAbout lead #{lead.id} (open it from Leads).{when}".strip(),
        assignee_ids=[user.id],
        source="lead",
        page_path=f"/employee/contacts/{lead.id}",
    )
    if t is None:
        raise AppError(
            409, "no_ticket_settings", "Tickets can't be raised until the super admin fills the lists."
        )
    await db.commit()
    return await ticket_service.one(db, t["id"])


async def set_status(db: AsyncSession, user: User, lead_id: int, status: str, outcome: str = "") -> None:
    lead = await _lead_for(db, user, lead_id, lock=True)
    # Status rules: responded_at and resolved_at (the timeline's "First reply", "Closed") match the status.
    if status == lead.status:
        raise AppError(409, "unchanged", f"This lead is already '{status}'.")
    if status == "new" and lead.responded_at is not None:
        raise AppError(
            409, "already_answered", "This lead was already answered; set it to 'contacted' instead."
        )
    outcome = outcome.strip()  # " Won " and "Won" are one outcome in the reports
    if status == "closed" and not outcome:
        # The screen always asks; a script or an old tab must not close a lead the outcome reports can't count
        raise AppError(422, "outcome_required", "Choose an outcome to close this lead.")
    if status != "closed" and (lead.assigned_to is None or lead.status == "closed"):
        # One buyer, one colleague: taking a free enquiry or reopening one is refused while the buyer is with
        # someone else (they, or an admin with Move, decide). Working your own open enquiry is never refused.
        other = await lead_person_service.holder_of(db, lead.person_id or lead.id, not_leads={lead.id})
        if other is not None and other.id != (lead.assigned_to or user.id):
            raise AppError(
                409,
                "buyer_with_colleague",
                f"This buyer is with {other.name}. Ask them, or an admin can use Move.",
                {"user_id": other.id},
            )
    before = {"status": lead.status, "assigned_to": lead.assigned_to}
    now = datetime.now(timezone.utc)
    lead.status = status
    if status in ("contacted", "closed") and lead.responded_at is None:
        lead.responded_at = now  # the first reply
    if status == "closed":
        lead.resolved_at = now
        lead.outcome = outcome or lead.outcome
    else:
        if before["status"] == "closed":
            lead.reopened_at = now  # re-opened (CR12, R4): kept for the lead's history
        lead.resolved_at = None  # open again: not closed any more
    if lead.assigned_to is None:
        lead.assigned_to = user.id  # whoever acts on an unassigned lead takes it
    audit_service.record(
        db,
        actor=user,
        action="lead.status_changed",
        entity_type="lead",
        entity_id=lead.id,
        before=before,
        after={"status": status, "assigned_to": lead.assigned_to, "outcome": lead.outcome},
    )
    if outcome:
        db.add(LeadNote(lead_id=lead.id, user_id=user.id, kind="outcome", text=outcome))
    if status != "new":
        lead.handed_warned_on = None  # answered: the leads page's take-back is over for it
    from app.services import leads_hub_service  # here: it imports this module

    await db.flush()
    if status != "closed":
        await lead_person_service.join_holder(
            db, lead.person_id or lead.id, user
        )  # the buyer's free ones come along
    await leads_hub_service.close_finished(db, user, await leads_hub_service.tickets_of(db, lead_id=lead.id))
    await db.commit()


async def add_note(db: AsyncSession, user: User, lead_id: int, kind: str, text: str) -> None:
    lead = await _lead_for(db, user, lead_id, lock=True)
    db.add(LeadNote(lead_id=lead.id, user_id=user.id, kind=kind, text=text.strip()))
    if kind in ("call", "email") and lead.status == "new":
        await set_status(db, user, lead_id, "contacted")  # logging a call/email = responded
        return
    await db.commit()


async def list_notes(db: AsyncSession, user: User, lead_id: int) -> list[dict]:
    await _lead_for(db, user, lead_id)
    rows = await db.execute(
        select(LeadNote, User.name)
        .join(User, User.id == LeadNote.user_id)
        .where(LeadNote.lead_id == lead_id)
        .order_by(LeadNote.id)
    )
    return [
        {"id": n.id, "kind": n.kind, "text": n.text, "user_name": name, "created_at": n.created_at}
        for n, name in rows.all()
    ]


async def return_open_leads(db: AsyncSession, by: User, owner: User) -> int:
    """The owner's account was disabled (R98, decided 18 Nov): their open (not closed) leads go back to
    unassigned so the team sees and picks them up; each gets a note and an audit row saying why. Closed leads
    keep their owner (the reports count them). Returns how many went back. The caller commits.
    Not moved (known gap, backlog): open tasks on those leads stay with the person."""
    leads = (
        await db.scalars(
            select(Lead).where(Lead.assigned_to == owner.id, Lead.status != "closed").with_for_update()
        )
    ).all()
    for lead in leads:
        lead.assigned_to = None
        db.add(
            LeadNote(
                lead_id=lead.id,
                user_id=by.id,
                kind="handover",
                text=f"Back to unassigned: {owner.name}'s account was switched off",
            )
        )
        audit_service.record(
            db,
            actor=by,
            action="lead.unassigned",
            entity_type="lead",
            entity_id=lead.id,
            before={"assigned_to": owner.id},
            after={"assigned_to": None, "why": "owner switched off"},
        )
    return len(leads)


async def assign(db: AsyncSession, user: User, lead_id: int, to_user_id: int) -> None:
    """Hand over (owner) or move (leads.view_all) a lead to a colleague. One buyer = one person: the buyer's other
    open enquiries go with it, those this user may move (leads.view_all: all of them; others: their own and free
    ones). The colleague gets one ticket for them; the old holder's assignment ticket closes by itself once
    nothing in it is open with them (close_finished)."""
    # The colleague first (shared lock), then the leads (id order): switching that colleague off
    # (auth_service.set_status) waits for this handover, or this waits for it, so a lead never lands on a
    # just-disabled account (R98). Same order as set_status (person, then leads): no deadlock.
    target = await db.get(User, to_user_id, with_for_update={"read": True}, populate_existing=True)
    # Can this user touch it at all (404 if not). Not locked here: the buyer's leads are locked next, in id order
    # (locking this one first could deadlock with another Move). A merge meanwhile drops it from `every`: 404 below.
    first = await _lead_for(db, user, lead_id)
    pid = first.person_id or first.id
    q = select(Lead).where(lead_person_service.PERSON == pid).order_by(Lead.id).with_for_update()
    every = (await db.scalars(q.execution_options(populate_existing=True))).all()
    lead = next((x for x in every if x.id == lead_id), None)
    if lead is None or not (_can_see_all(user) or lead.assigned_to in (None, user.id)):
        raise AppError(404, "not_found", "Lead not found.")  # taken by someone else while we waited
    if target is None or target.status != "active":
        raise AppError(422, "bad_user", "Pick an active colleague.")
    if "leads.view" not in effective_permissions(target):
        raise AppError(422, "bad_user", f"{target.name} can't work on leads.")
    may = _can_see_all(user)
    if not may and lead.assigned_to is None:
        # Handing over a FREE enquiry never splits a buyer: refused when the buyer is with a colleague other than
        # you or them (your own enquiry you may always hand over)
        other = await lead_person_service.holder_of(
            db, pid, not_leads={x.id for x in every if x.assigned_to in (None, user.id)}
        )
        if other is not None and other.id not in (user.id, target.id):
            raise AppError(
                409, "buyer_with_colleague", f"This buyer is with {other.name}: ask them, or an admin."
            )
    moving = [lead] + [
        x
        for x in every
        if x.id != lead.id
        and x.status != "closed"
        and x.assigned_to != target.id
        and (may or x.assigned_to in (None, user.id))
    ]
    for x in moving:
        before = x.assigned_to
        x.assigned_to = target.id
        x.handed_at = x.handed_warned_on = None  # handed over by hand: the leads page's take-back clock stops
        db.add(LeadNote(lead_id=x.id, user_id=user.id, kind="handover", text=f"Assigned to {target.name}"))
        audit_service.record(
            db,
            actor=user,
            action="lead.assigned",
            entity_type="lead",
            entity_id=x.id,
            before={"assigned_to": before},
            after={"assigned_to": target.id, "with_lead": lead.id}
            if x is not lead
            else {"assigned_to": target.id},
        )
    if target.id != user.id:
        still_open = [x for x in moving if x.status != "closed"]
        if still_open:  # the new holder's ticket: deadlines and reminders follow the buyer
            await lead_person_service.add_to_ticket(db, user, target, pid, still_open)
        more = f" and {len(moving) - 1} more enquiries from this buyer" if len(moving) > 1 else ""
        notification_service.notify(
            db,
            [target.id],
            "lead.assigned",
            f"Lead assigned to you: {lead.name}",
            f"From {user.name}{more}.",
            "/employee/dashboard",
        )
        await notification_service.copy_to_admins(
            db,
            "lead.assigned",
            f"Lead given to {target.name}: {lead.name}",
            f"From {user.name}{more}.",
            "/admin/leads",
            actor=user.id,
            told=[target.id],
        )
    await db.flush()
    from app.services import leads_hub_service  # here: it imports this module

    tickets = {t for x in moving for t in await leads_hub_service.tickets_of(db, lead_id=x.id)}
    await leads_hub_service.close_finished(
        db, user, sorted(tickets)
    )  # the old holder's ticket, now empty, closes
    await db.commit()


async def counts(db: AsyncSession) -> dict[str, int]:
    rows = await db.execute(select(Lead.status, func.count()).group_by(Lead.status))
    return {s: n for s, n in rows.all()}


async def people_count(db: AsyncSession) -> int:
    """How many people sent the leads (group_contacts: same phone or email = one person), the number the Leads
    page lists. The 5000 newest leads."""
    # Only the phone and email (all group_contacts reads), not the whole rows with their messages
    q = select(Lead.phone, Lead.email).order_by(Lead.created_at.desc(), Lead.id.desc()).limit(5000)
    return len(group_contacts([SimpleNamespace(phone=p, email=e) for p, e in (await db.execute(q)).all()]))  # type: ignore[misc]


async def weekly_counts(db: AsyncSession, now: datetime | None = None) -> tuple[int, int]:
    """Leads received in the last 7 days, and in the 7 days before that (rolling windows, so no
    week-start or time zone question). Feeds the trend arrow on the admin overview."""
    now = now or datetime.now(timezone.utc)
    week_ago, two_weeks_ago = now - timedelta(days=7), now - timedelta(days=14)

    async def between(start: datetime, end: datetime) -> int:
        q = select(func.count()).select_from(Lead).where(Lead.created_at >= start, Lead.created_at < end)
        return await db.scalar(q) or 0

    return await between(week_ago, now), await between(two_weeks_ago, week_ago)
