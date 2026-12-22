"""One buyer = one person (decided by Vineet, 13 Dec 2026).

- Same person: the same phone (every digit, at least 6) OR the same email (case ignored), also through a third
  enquiry (A and B share a phone, B and C an email: one person). `leads.person_id` = the smallest lead id among them
  (migration 0058 filled it for old leads; `link` sets it for each new one).
- One person stays with one colleague: once someone holds one of a buyer's open enquiries, the buyer's other open
  enquiries go to them too (`join_holder`), with a note, a bell and their ticket.
- The holder: the colleague with the buyer's newest open enquiry, if still active and allowed leads.view. On leave
  still counts: they own the buyer. Two holders can happen (data from before this rule, or a new enquiry that ties
  two held buyers together): each keeps working their own enquiries; Move puts the buyer with one (backlog: tell
  an admin when a merge joins two holders).

Locks: `link` takes a transaction lock per phone / email key (sorted), so two enquiries from one new buyer saved at
the same moment still become one person. `join_holder` may run while the caller already holds lead rows (a merge,
the take-back job), so it never WAITS for the holder's account row: it takes it with SKIP LOCKED (being switched
off right now: nothing is joined, the job tries again later). Waiting there could deadlock with switching an
account off, which locks the account first and then its leads.
"""

import zlib
from datetime import datetime, timezone

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import effective_permissions
from app.models.assignment import AssignmentItem
from app.models.lead import Lead, LeadNote
from app.models.ticket import Ticket
from app.models.user import User
from app.services import notification_service, ticket_work_service


def keys_of(phone: str | None, email: str | None) -> list[str]:
    """What ties an enquiry to a person: its full phone number (every digit, country code included, so
    "+91 98765 43210" and "+1 98765 43210" stay two people) and its email."""
    keys = []
    digits = "".join(ch for ch in (phone or "") if ch in "0123456789")
    # A placeholder ("0000000000", "1234567890") is nobody's number: it would make strangers one buyer
    if len(digits) >= 6 and len(set(digits)) > 1 and digits not in "01234567890123456789":
        keys.append(f"p:{digits}")
    if email:
        keys.append(f"e:{email.lower()}")
    return keys


PERSON = func.coalesce(Lead.person_id, Lead.id)  # a lead saved without `link` is its own person
_DIGITS = func.regexp_replace(Lead.phone, "[^0-9]", "", "g")


async def link(db: AsyncSession, lead: Lead) -> int:
    """Give a just-flushed lead its person: the person of every enquiry it matches (followed through links). If it
    ties two persons together, they become one (the smaller id). Returns the person id. The caller commits."""
    keys = sorted(set(keys_of(lead.phone, lead.email)))
    for k in keys:  # sorted: two savers always take them in the same order
        await db.execute(
            text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(f"lead_person:{k}".encode())}
        )
    found: dict[int, int] = {}  # lead id -> its person
    seen = set(keys)
    todo = set(keys)
    for _ in range(10):  # each round adds the keys of newly found leads; 10 rounds is far more than real data
        phones = [k[2:] for k in todo if k.startswith("p:")]
        emails = [k[2:] for k in todo if k.startswith("e:")]
        if not phones and not emails:
            break
        q = select(Lead.id, PERSON, Lead.phone, Lead.email).where(
            or_(_DIGITS.in_(phones), func.lower(Lead.email).in_(emails)), Lead.id != lead.id
        )
        if found:
            q = q.where(Lead.id.not_in(list(found)))
        todo = set()
        for lid, pid, phone, email in (await db.execute(q)).all():
            found[lid] = pid
            todo.update(k for k in keys_of(phone, email) if k not in seen)
        seen |= todo
    persons = set(found.values())
    pid = min(persons | {lead.id})
    others = persons - {pid}
    if others:  # this enquiry joins two buyers we had as two people: one person now
        await db.execute(
            update(Lead)
            .where(PERSON.in_(others))
            .values(person_id=pid)
            .execution_options(synchronize_session=False)
        )
    lead.person_id = pid
    await db.flush()
    return pid


async def holder_of(db: AsyncSession, pid: int, *, not_leads: set[int] | None = None) -> User | None:
    """Who holds this buyer: the colleague with their newest open enquiry, if active and allowed leads.view.
    not_leads: enquiries to leave out (the ones being saved right now)."""
    q = (
        select(User)
        .join(Lead, Lead.assigned_to == User.id)
        .where(PERSON == pid, Lead.status != "closed")
        .order_by(Lead.created_at.desc(), Lead.id.desc())
        .limit(1)
    )
    if not_leads:
        q = q.where(Lead.id.not_in(list(not_leads)))
    u = await db.scalar(q)
    if u is None or u.status != "active" or "leads.view" not in effective_permissions(u):
        return None
    return u


async def join_holder(
    db: AsyncSession, pid: int, actor: User | None = None
) -> tuple[User | None, list[Lead]]:
    """The buyer's free open enquiries (nobody has them) go to the buyer's holder. Returns (holder, moved).
    Nothing to do (no holder, nothing free): (holder, []). The caller commits."""
    who = await holder_of(db, pid)
    if who is None:
        return None, []
    # The holder first (shared lock, never waiting: see the module notes), then the leads in id order; then check
    # nothing changed meanwhile
    who = await db.get(
        User, who.id, with_for_update={"read": True, "skip_locked": True}, populate_existing=True
    )
    if who is None:
        return None, []
    every = select(Lead).where(PERSON == pid).order_by(Lead.id)
    leads = (
        await db.scalars(every.with_for_update(skip_locked=True).execution_options(populate_existing=True))
    ).all()
    if len(leads) != await db.scalar(select(func.count()).select_from(every.subquery())):
        return who, []  # one is being saved right now: never wait here (deadlock), the next run joins it
    again = await holder_of(db, pid)
    if who is None or again is None or again.id != who.id:
        return again, []  # someone moved the buyer meanwhile: the next run sorts it out
    free = [x for x in leads if x.assigned_to is None and x.status != "closed"]
    if not free:
        return who, []
    now = datetime.now(timezone.utc)
    for x in free:
        x.assigned_to, x.handed_at, x.handed_warned_on = who.id, now, None
        db.add(
            LeadNote(
                lead_id=x.id,
                user_id=actor.id if actor else who.id,
                kind="handover",  # a note needs an author
                text=f"Assigned to {who.name}: this buyer is already with them",
            )
        )
    await add_to_ticket(db, actor, who, pid, free)
    names = ", ".join(sorted({x.display_name for x in free}))
    notification_service.notify(
        db,
        [who.id],
        "lead.assigned",
        f"New enquiry from your buyer: {names}"[:200],
        "This buyer is already with you, so the new enquiry came to you.",
        "/employee/dashboard",
    )
    return who, free


async def add_to_ticket(
    db: AsyncSession, actor: User | None, who: User, pid: int, leads: list[Lead]
) -> int | None:
    """Put these enquiries on the holder's open assignment ticket for this buyer; none open: a new ticket.
    Returns the ticket id (None when the super admin left the ticket lists empty: the work never fails)."""
    open_ticket = await db.scalar(
        select(AssignmentItem.ticket_id)
        .join(Ticket, Ticket.id == AssignmentItem.ticket_id)
        .join(Lead, Lead.id == AssignmentItem.lead_id)
        .where(
            AssignmentItem.user_id == who.id,
            PERSON == pid,
            Ticket.done_at.is_(None),
            Ticket.deleted_at.is_(None),
        )
        .order_by(AssignmentItem.ticket_id.desc())
        .limit(1)
    )
    tid = open_ticket
    if (
        tid is not None
    ):  # never the same enquiry twice on one ticket (a Move to the person who has it already)
        on_it = set(await db.scalars(select(AssignmentItem.lead_id).where(AssignmentItem.ticket_id == tid)))
        leads = [x for x in leads if x.id not in on_it]
        if not leads:
            return tid
    if tid is None:
        first = leads[0]
        t = await ticket_work_service.work_ticket(
            db,
            actor,
            title=f"Enquiry from {first.display_name}"[:200]
            if len(leads) == 1
            else f"{len(leads)} enquiries from {first.display_name}"[:200],
            description=(
                f"Given to {who.name}: this buyer is already with you. Work it on My leads. This ticket closes by itself"
                " when none of these enquiries is still open with you."
            ),
            assignee_ids=[who.id],
            source="assignment",
            page_path="/employee/dashboard",
        )
        tid = t and t["id"]
    if tid:
        for x in leads:
            db.add(AssignmentItem(ticket_id=tid, user_id=who.id, lead_id=x.id))
    return tid


async def split_people(db: AsyncSession) -> list[int]:
    """Buyers that have an open enquiry with someone AND a free open one (old data, or a race): the job joins them."""
    held = func.count().filter(Lead.assigned_to.is_not(None))
    free = func.count().filter(Lead.assigned_to.is_(None))
    q = (
        select(PERSON.label("p"))
        .where(Lead.status != "closed")
        .group_by(PERSON)
        .having(held > 0, free > 0)
        .order_by(PERSON)
        .limit(
            5000
        )  # all of them in practice: one that can't be joined (holder off) must not hide the others
    )
    return list(await db.scalars(q))
