"""Reading leads: the list, one contact with all their enquiries and tickets, same-person check."""

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.assignment import AssignmentItem
from app.models.catalog import Category, Product
from app.models.lead import Lead, LeadNote
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.lead import LeadOut
from app.services import lead_person_service, ticket_settings_service
from app.services.leads._common import _can_see_all, _lead_for, _match_keys, _visible


async def list_for(
    db: AsyncSession,
    user: User,
    status: str | None = None,
    owner: int | None = None,
    all_leads: bool = False,
    limit: int = 200,
    offset: int = 0,
    source: str | None = None,
    lead_ids: list[int] | None = None,
    any_owner: bool = False,
) -> list[LeadOut]:
    owner_user = User.__table__.alias("owner")
    creator = User.__table__.alias("creator")
    notes = select(LeadNote.lead_id, func.count().label("n")).group_by(LeadNote.lead_id).subquery()
    q = (
        select(Lead, Product.name, Category.name, owner_user.c.name, notes.c.n, creator.c.name)
        .outerjoin(Product, Product.id == Lead.product_id)
        .outerjoin(Category, Category.id == Lead.category_id)
        .outerjoin(owner_user, owner_user.c.id == Lead.assigned_to)
        .outerjoin(creator, creator.c.id == Lead.created_by)
        .outerjoin(notes, notes.c.lead_id == Lead.id)
        .order_by(Lead.created_at.desc())
        .limit(limit)
        .offset(offset)  # older pages: ?offset=500
    )
    if not any_owner and not (all_leads and _can_see_all(user)):
        # My leads + unassigned ones anyone may pick up. (any_owner: only for a lead this user just saved.)
        q = q.where((Lead.assigned_to == user.id) | (Lead.assigned_to.is_(None)))
    if status:
        q = q.where(Lead.status == status)
    if owner:
        q = q.where(Lead.assigned_to == owner)
    if source:
        q = q.where(Lead.source == source)
    if lead_ids is not None:
        q = q.where(Lead.id.in_(lead_ids))
    out = []
    for lead, product_name, category_name, owner_name, note_count, creator_name in (
        await db.execute(q)
    ).all():
        out.append(
            LeadOut(
                id=lead.id,
                source=lead.source,
                name=lead.name,
                display_name=lead.display_name,
                company=lead.company,
                email=lead.email,
                phone=lead.phone,
                country=lead.country,
                buyer_type=lead.buyer_type,
                quantity=lead.quantity,
                message=lead.message,
                chat_summary=lead.chat_summary,
                source_page=lead.source_page,
                status=lead.status,
                product_name=product_name,
                category_name=category_name,
                created_at=lead.created_at,
                assigned_to=lead.assigned_to,
                owner_name=owner_name,
                responded_at=lead.responded_at,
                resolved_at=lead.resolved_at,
                outcome=lead.outcome,
                note_count=note_count or 0,
                updated_at=lead.updated_at,
                created_by_name=creator_name,
                extra=lead.extra or {},
            )
        )
    return out


def group_contacts(leads: list[Lead]) -> list[list[Lead]]:
    """Leads of the same person, grouped. Two leads are one person when they share the phone OR the email,
    also through a third lead (A and B share a phone, B and C an email: all three are one person).
    Keeps the order given (newest first), inside each group and between groups."""
    parent = list(range(len(leads)))  # "union-find": each lead points towards its group's first lead

    def top(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    first_with: dict[str, int] = {}
    for i, lead in enumerate(leads):
        for k in _match_keys(lead):
            a, b = top(i), top(first_with.setdefault(k, i))
            parent[max(a, b)] = min(a, b)  # the newer lead stays the group's head
    groups: dict[int, list[Lead]] = {}
    for i, lead in enumerate(leads):
        groups.setdefault(top(i), []).append(lead)
    return list(groups.values())


async def contact_detail(db: AsyncSession, user: User, lead_id: int) -> dict:
    """One lead, with every other enquiry of the same person (for the contact page)."""
    lead = await _lead_for(db, user, lead_id)
    # The same person as the Leads list (person_id), so both always agree on who belongs to whom
    pid = lead.person_id or lead.id
    same = list(await db.scalars(_visible(select(Lead.id).where(lead_person_service.PERSON == pid), user)))
    rows = await list_for(db, user, all_leads=True, limit=200, lead_ids=same or [lead.id])
    this = next((r for r in rows if r.id == lead.id), None)
    if this is None:  # can see it (checked above) but the list didn't bring it: never expected
        raise AppError(404, "not_found", "Lead not found.")
    return {"lead": this, "enquiries": rows, "tickets": await _tickets_on(db, lead.id)}


async def _tickets_on(db: AsyncSession, lead_id: int) -> list[dict]:
    """The work tickets this enquiry is on (given from the Leads page, or its buyer's new enquiry): deadlines and
    reminders run there, not on the lead (decided 13 Dec). Open ones first, newest first."""
    rows = (
        await db.execute(
            select(Ticket.id, Ticket.number, Ticket.title, Ticket.done_at, User.name)
            .join(AssignmentItem, AssignmentItem.ticket_id == Ticket.id)
            .join(Lead, Lead.id == AssignmentItem.lead_id)
            .outerjoin(User, User.id == AssignmentItem.user_id)
            # Only the tickets of whoever holds it now (after a Move, the old holder's ticket isn't this lead's)
            .where(
                AssignmentItem.lead_id == lead_id,
                AssignmentItem.user_id == Lead.assigned_to,
                Ticket.deleted_at.is_(None),
            )
            .order_by(Ticket.done_at.is_not(None), Ticket.id.desc())
            .limit(20)
        )
    ).all()
    if not rows:
        return []
    prefix = (await ticket_settings_service.get_settings(db))[
        "prefix"
    ]  # the label people know (T-41), not the id
    return [
        {"id": i, "label": f"{prefix}{num}", "title": t, "open": d is None, "with": n}
        for i, num, t, d, n in rows
    ]


async def same_person(db: AsyncSession, user: User, phone: str, email: str) -> dict:
    """Before saving a lead: does this person already have leads (same phone or email, the Contacts rule)?
    Only leads this user may see are counted, so it never tells anyone about someone else's buyers.
    Asks the database for matching leads (not a newest-N list), then follows the links the Contacts page
    follows: a lead found by phone may carry an email that ties in more leads."""
    keys = set(_match_keys(Lead(phone=phone.strip()[:40], email=email.strip()[:255])))
    digits = func.regexp_replace(Lead.phone, "[^0-9]", "", "g")  # the same digits _match_keys compares
    found: dict[int, Lead] = {}
    for _ in range(10):  # each round adds the keys of newly found leads; 10 rounds is far more than real data
        phones = [k[2:] for k in keys if k.startswith("p:")]
        emails = [k[2:] for k in keys if k.startswith("e:")]
        if not phones and not emails:
            break
        q = _visible(select(Lead).where(or_(digits.in_(phones), func.lower(Lead.email).in_(emails))), user)
        if found:
            q = q.where(Lead.id.not_in(list(found)))
        new = (await db.scalars(q)).all()
        if not new:
            break
        for lead in new:
            found[lead.id] = lead
            keys.update(_match_keys(lead))
    if not found:
        return {"count": 0, "lead_id": None}
    newest = max(found.values(), key=lambda x: (x.created_at, x.id))
    return {"count": len(found), "lead_id": newest.id}
