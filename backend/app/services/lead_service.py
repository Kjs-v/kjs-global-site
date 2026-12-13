"""Leads: capture from the website/Koko, SLA timers, notes, hand-over, escalation.

SLA (config/sla.ini): respond (first "contacted") within respond_minutes, close within
resolve_minutes. The clock only runs in working hours (shift_start–shift_end in
config/app.ini, Mon–Sat minus holidays), so a lead that arrives on Saturday night is
due on Monday morning, not "overdue" at midnight.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.core.rate_limit import lead_limiter
from app.jobs.runner import job
from app.models.assignment import AssignmentItem
from app.models.catalog import Category, Product
from app.models.lead import Lead, LeadNote
from app.models.task import Task
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.lead import ChatMessage, InternalLeadFormIn, InternalLeadIn, LeadIn, LeadOut
from app.services import (
    audit_service,
    content_service,
    file_service,
    koko_service,
    lead_person_service,
    lead_reader,
    notification_service,
    ticket_settings_service,
    task_service,
    ticket_service,
)
from app.services.attendance_service import local_day, to_utc
from app.services.calendar_service import CalendarService, holiday_set

log = logging.getLogger(__name__)


# ---------- SLA maths (pure functions, unit tested) ----------
def _work_window(day: date) -> tuple[datetime, datetime]:
    c = cfg().app
    return to_utc(day, c.shift_start), to_utc(day, c.shift_end)


def add_work_minutes(start: datetime, minutes: int, holidays: set[date]) -> datetime:
    """`start` + `minutes` of working time (skips nights, Sundays and holidays)."""
    day, left, cursor = local_day(start), timedelta(minutes=minutes), start
    for _ in range(400):  # safety: never loop forever on a bad config
        if CalendarService.is_working_day(day, holidays):
            open_, close = _work_window(day)
            cursor = max(cursor, open_)
            if cursor < close:
                if cursor + left <= close:
                    return cursor + left
                left -= close - cursor
        day += timedelta(days=1)
        cursor = _work_window(day)[0]
    return cursor


def work_minutes_between(start: datetime, end: datetime, holidays: set[date]) -> int:
    """Working minutes from `start` to `end` (nights, Sundays and holidays don't count): the opposite of
    add_work_minutes. 0 when `end` is not after `start`."""
    if end <= start:
        return 0
    total, day = timedelta(0), local_day(start)
    for _ in range(400):  # safety, as in add_work_minutes
        if day > local_day(end):
            break
        if CalendarService.is_working_day(day, holidays):
            open_, close = _work_window(day)
            lo, hi = max(start, open_), min(end, close)
            if hi > lo:
                total += hi - lo
        day += timedelta(days=1)
    return int(total.total_seconds() // 60)


def sla(lead: Lead, now: datetime, holidays: set[date]) -> dict:
    s = cfg().sla
    respond_due = add_work_minutes(lead.created_at, s.respond_minutes, holidays)
    resolve_due = add_work_minutes(lead.reopened_at or lead.created_at, s.resolve_minutes, holidays)
    if lead.status == "closed":
        return {
            "sla_state": "done",
            "sla_label": "Closed",
            "respond_due_at": respond_due,
            "resolve_due_at": resolve_due,
            "timer_used": None,
        }
    stage, due = ("Respond", respond_due) if lead.status == "new" else ("Resolve", resolve_due)
    mins = int((due - now).total_seconds() // 60)
    if mins < 0:
        state, label = "overdue", f"{stage} overdue by {_human(-mins)}"
    elif mins <= cfg().leads.due_soon_minutes:
        state, label = "due_soon", f"{stage} in {_human(mins)}"
    else:
        state, label = "ok", f"{stage} in {_human(mins)}"
    # How much of the current timer is used, 0 to 1, in working minutes like the deadline itself (a night
    # or a Sunday uses none of it). The leads list draws it as a ring. Overdue = a full ring.
    if state == "overdue":
        used = 1.0
    else:
        start = lead.created_at if lead.status == "new" else (lead.reopened_at or lead.created_at)
        total = s.respond_minutes if lead.status == "new" else s.resolve_minutes
        used = min(1.0, work_minutes_between(start, now, holidays) / total) if total > 0 else 1.0
    return {
        "sla_state": state,
        "sla_label": label,
        "respond_due_at": respond_due,
        "resolve_due_at": resolve_due,
        "timer_used": round(used, 3),
    }


def _human(mins: int) -> str:
    if mins < 60:
        return f"{mins} min"
    if mins < 60 * 24:
        return f"{mins // 60} h {mins % 60} min"
    return f"{mins // (60 * 24)} d"


# ---------- Capture ----------
FEATURE_OF_SOURCE = {"koko": "koko"}  # lead source -> features.ini switch


async def create(
    db: AsyncSession, data: LeadIn, ip_hash: str | None, rate_key: str | None = None
) -> Lead | None:
    if data.website:  # honeypot filled = bot. Pretend success, save nothing.
        return None
    # A source whose feature is switched off (config/features.ini) is refused, not only hidden (CR8)
    flag = FEATURE_OF_SOURCE.get(data.source)
    if flag and not getattr(cfg().features, flag):
        raise AppError(404, "feature_off", "This form is not available right now.")
    lead_limiter.check(rate_key or ip_hash)
    # The AI summary before the lead is saved. Only the saved transcript is read first, and the connection is
    # given back (commit) before the AI call: an LLM call takes seconds, and holding a database connection
    # that long would starve other requests when several visitors chat.
    summary = ""
    if data.source == "koko" and (data.chat or data.chat_id):
        # What Koko said comes from the saved transcript, never the browser's copy (R71): a visitor could add
        # "Koko: we confirmed 90% off" and the summary would tell sales Koko promised it. Without a saved
        # chat, only the visitor's own lines go in.
        stored = await content_service.stored_chat(db, data.chat_id, ip_hash) or []
        await db.commit()  # give the connection back before the slow AI call
        chat = [
            ChatMessage(role=m["role"], content=str(m["content"])[: cfg().koko.message_max])
            for m in stored
            if isinstance(m, dict)
            and m.get("role") in ("user", "assistant")
            and isinstance(m.get("content"), str)
        ] or [m for m in data.chat if m.role == "user"]
        while len(chat) > 1 and sum(len(m.content) for m in chat) > cfg().koko.chat_max:
            chat = chat[
                1:
            ]  # the newest lines within chat_max: a long chat must not make the summary call huge
        summary = await koko_service.summarise_chat(chat) if chat else ""

    product_id = category_id = None
    if data.product_slug:
        p = await db.scalar(select(Product).where(Product.slug == data.product_slug))
        if p:
            product_id, category_id = p.id, p.category_id
    if data.category_slug and category_id is None:
        category_id = await db.scalar(select(Category.id).where(Category.slug == data.category_slug))

    lead = Lead(
        source=data.source,
        name=data.name.strip(),
        company=data.company.strip(),
        email=data.email or "",
        phone=data.phone.strip(),
        country=data.country.strip(),
        buyer_type=data.buyer_type,
        product_id=product_id,
        category_id=category_id,
        quantity=data.quantity,
        message=data.message.strip(),
        chat_summary=summary,
        source_page=data.source_page,
        consent=True,
        consent_at=datetime.now(timezone.utc),
        ip_hash=ip_hash,
        status="new",
    )
    db.add(lead)
    await db.flush()
    # One buyer = one person: tie it to their other enquiries; a buyer already with someone goes to them
    await lead_person_service.join_holder(db, await lead_person_service.link(db, lead))
    audit_service.record(
        db,
        actor=None,
        action="lead.created",
        entity_type="lead",
        entity_id=lead.id,
        after={"source": lead.source},
        ip_hash=ip_hash,
    )
    who = f"{lead.name}{f' ({lead.company})' if lead.company else ''}"
    notification_service.notify(
        db,
        await notification_service.users_with(db, "leads.view_all"),
        "lead.new",
        f"New lead: {who}",
        lead.message[:300] or lead.chat_summary[:300],
        "/admin/leads",
    )
    await db.commit()
    log.info("lead.created", extra={"lead_id": lead.id, "source": lead.source})
    return lead


# ---------- Reading ----------
def _can_see_all(user: User) -> bool:
    return "leads.view_all" in effective_permissions(user)


async def list_for(
    db: AsyncSession,
    user: User,
    status: str | None = None,
    owner: int | None = None,
    sla_state: str | None = None,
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
    if sla_state and sla_state != "done":
        # Only open leads can be overdue / due soon. Filter them in SQL and look past the newest
        # `limit` rows, otherwise an old overdue lead would vanish from the "overdue" list.
        q = q.where(Lead.status != "closed").limit(2000)
    if owner:
        q = q.where(Lead.assigned_to == owner)
    if source:
        q = q.where(Lead.source == source)
    if lead_ids is not None:
        q = q.where(Lead.id.in_(lead_ids))
    now = datetime.now(timezone.utc)
    holidays = await holiday_set(db, now.year - 1, now.year + 1)
    out = []
    for lead, product_name, category_name, owner_name, note_count, creator_name in (
        await db.execute(q)
    ).all():
        timers = sla(lead, now, holidays)
        if sla_state and timers["sla_state"] != sla_state:
            continue
        out.append(
            LeadOut(
                id=lead.id,
                source=lead.source,
                name=lead.name,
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
                **timers,
            )
        )
    return out


# ---------- Lead management: contacts, one lead, internal leads, tasks on a lead ----------
def _match_keys(lead: Lead) -> list[str]:
    """What ties a lead to a person: its full phone number (every digit, country code included, so
    "+91 98765 43210" and "+1 98765 43210" stay two people) and its email."""
    return lead_person_service.keys_of(lead.phone, lead.email)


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


def _visible(q, user: User):
    """Leads this person may see: all (leads.view_all), else their own + unassigned ones."""
    if _can_see_all(user):
        return q
    return q.where((Lead.assigned_to == user.id) | (Lead.assigned_to.is_(None)))


async def contacts(db: AsyncSession, user: User) -> list[dict]:
    """One row per person, newest first. Grouped in Python (group_contacts): a few thousand leads is
    nothing, and "same phone or same email" is easier to read here than in SQL."""
    q = _visible(select(Lead).order_by(Lead.created_at.desc(), Lead.id.desc()), user).limit(5000)
    out = []
    for g in group_contacts(list((await db.scalars(q)).all())):
        newest = g[0]  # its name / phone are the ones shown
        inactive = sum(x.status == "closed" for x in g)
        out.append(
            {
                "lead_id": newest.id,
                "name": newest.name,
                "phone": newest.phone,
                # an older enquiry may carry the email the newest one left out
                "email": next((x.email for x in g if x.email), newest.email),
                "active": len(g) - inactive,
                "inactive": inactive,
                "total": len(g),
                "last_at": newest.created_at,
            }
        )
    return out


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
            .where(AssignmentItem.lead_id == lead_id, AssignmentItem.user_id == Lead.assigned_to, Ticket.deleted_at.is_(None))
            .order_by(Ticket.done_at.is_not(None), Ticket.id.desc())
            .limit(20)
        )
    ).all()
    if not rows:
        return []
    prefix = (await ticket_settings_service.get_settings(db))["prefix"]  # the label people know (T-41), not the id
    return [{"id": i, "label": f"{prefix}{num}", "title": t, "open": d is None, "with": n} for i, num, t, d, n in rows]


def new_internal_lead(user: User, data: InternalLeadIn, category_id: int | None) -> Lead:
    """A new internal lead (not yet in the database), the same for one typed in and one imported."""
    return Lead(
        source="internal",
        name=data.name.strip(),
        company=data.company.strip(),
        email=data.email or "",
        phone=data.phone.strip(),
        country=data.country.strip(),
        buyer_type=data.buyer_type,
        category_id=category_id,
        quantity=data.quantity,
        message=data.message.strip(),
        source_page="",
        consent=True,
        consent_at=datetime.now(timezone.utc),
        ip_hash=None,
        status="new",
        assigned_to=user.id,
        created_by=user.id,
        extra=dict(data.extra),
    )


def _audit_extra(
    db: AsyncSession, user: User, added: list[str], rejected: list[str], lead_ids: list[int]
) -> None:
    """Who added or rejected which file columns, for which lead(s). Column names only: the values are the
    customer's data and stay on the lead itself."""
    if not added and not rejected:
        return
    audit_service.record(
        db,
        actor=user,
        action="lead.extra_columns",
        entity_type="lead",
        entity_id=lead_ids[0] if len(lead_ids) == 1 else None,
        after={"added": sorted(added), "rejected": sorted(set(rejected)), "lead_ids": lead_ids},
    )


async def create_internal(db: AsyncSession, user: User, data: InternalLeadFormIn) -> LeadOut:
    """A lead a staff member types in. Source "internal", theirs from the start (assigned + created by them).
    No visitor ticked a consent box: the staff member spoke to the buyer, and that conversation is the consent
    (an assumption, noted for KJS to confirm)."""
    category_id = None
    if data.category_slug:
        category_id = await db.scalar(select(Category.id).where(Category.slug == data.category_slug))
    lead = new_internal_lead(user, data, category_id)
    db.add(lead)
    await db.flush()
    moved_to = (await to_holder(db, user, [lead])).get(lead.id)
    audit_service.record(
        db,
        actor=user,
        action="lead.created",
        entity_type="lead",
        entity_id=lead.id,
        after={"source": "internal", "assigned_to": lead.assigned_to},
    )
    _audit_extra(db, user, list(data.extra), data.extra_rejected, [lead.id])
    await db.commit()
    log.info("lead.created", extra={"lead_id": lead.id, "source": "internal"})
    out = (await list_for(db, user, all_leads=True, limit=1, lead_ids=[lead.id], any_owner=True))[0]
    return out.model_copy(update={"moved_to": moved_to})


async def to_holder(db: AsyncSession, user: User, leads: list[Lead]) -> dict[int, str]:
    """Leads this user just typed in, imported or made (theirs, flushed): tie each to its buyer. A buyer already
    with a colleague: those leads go to that colleague. Otherwise they stay with this user, and the buyer's free
    enquiries join them (one buyer, one person). Returns {lead id: colleague's name} for the ones that went.
    Leads of this same save never count as the holder (two rows of one buyer in a file stay together)."""
    fresh = {x.id for x in leads}
    pids: dict[int, list[Lead]] = {}
    for x in leads:
        pids.setdefault(await lead_person_service.link(db, x), []).append(x)
    moved: dict[int, str] = {}
    for pid, mine in pids.items():
        other = await lead_person_service.holder_of(db, pid, not_leads=fresh)
        if other is not None and other.id != user.id:
            for x in mine:
                x.assigned_to = None
            await db.flush()
            await lead_person_service.join_holder(db, pid, user)
        else:
            await lead_person_service.join_holder(db, pid, user)
        for x in mine:
            if x.assigned_to is None:  # the colleague changed meanwhile: it stays with this user, never lost
                x.assigned_to = user.id
            elif x.assigned_to != user.id:
                moved[x.id] = (await db.get(User, x.assigned_to)).name
    await db.flush()
    return moved


async def read_lead_file(db: AsyncSession, filename: str, data: bytes) -> dict:
    """An Excel / CSV file read for the New internal lead form (see lead_reader). Nothing is saved."""
    cats = (await db.scalars(select(Category))).all()
    names = {c.slug.lower(): c.slug for c in cats} | {c.name.lower(): c.slug for c in cats}
    out = await asyncio.to_thread(lead_reader.read, filename, data, names)  # openpyxl is slow and blocking
    # Counts only: the values are customers' personal data, which never go in the logs
    log.info("lead.file_read", extra={"leads": len(out["leads"]), "more_rows": out["more_rows"]})
    return out


# ---------- Bulk import: each row of an Excel / CSV file becomes an internal lead ----------
LABELS = {
    "name": "Name",
    "company": "Company",
    "email": "Email",
    "phone": "Phone",
    "country": "Country",
    "buyer_type": "Buyer type",
    "category_slug": "Interested in",
    "quantity": "Quantity",
    "message": "What they need",
}


def _as_input(fields: dict) -> dict:
    """A row read from a file, shaped like the form sends it (empty email / category = none)."""
    return fields | {
        "email": fields.get("email") or None,
        "category_slug": fields.get("category_slug") or None,
    }


def _problems(fields: dict) -> list[str]:
    """Why this row can't become a lead, in words for the screen (empty = it can). Same checks as the form."""
    try:
        InternalLeadIn.model_validate(_as_input(fields))
        return []
    except ValidationError as e:
        out = []
        for err in e.errors():
            field = str(err["loc"][0]) if err["loc"] else ""
            msg = err["msg"].removeprefix("Value error, ")
            out.append(f"{LABELS.get(field, field)}: {msg}" if field else msg)
        return out


async def _known_keys(db: AsyncSession, user: User, keys: set[str]) -> set[str]:
    """Which of these phone / email keys already belong to leads this user can see (one query for all rows)."""
    phones = [k[2:] for k in keys if k.startswith("p:")]
    emails = [k[2:] for k in keys if k.startswith("e:")]
    if not phones and not emails:
        return set()
    digits = func.regexp_replace(Lead.phone, "[^0-9]", "", "g")
    q = _visible(select(Lead).where(or_(digits.in_(phones), func.lower(Lead.email).in_(emails))), user)
    return {k for lead in (await db.scalars(q)).all() for k in _match_keys(lead)} & keys


async def import_preview(db: AsyncSession, user: User, filename: str, data: bytes) -> dict:
    """Bulk import, step 1: every row read and checked, nothing saved. Each row says what's wrong with it
    (if anything) and whether the person is already in our leads or appears earlier in the same file."""
    cats = (await db.scalars(select(Category))).all()
    names = {c.slug.lower(): c.slug for c in cats} | {c.name.lower(): c.slug for c in cats}
    max_rows = cfg().leads.import_max_rows
    out = await asyncio.to_thread(lead_reader.read, filename, data, names, max_rows)
    if out["more_rows"]:  # never cut silently: they would think every row was imported
        raise AppError(
            422,
            "too_many_rows",
            f"This file has more than {max_rows} rows. Please split it into smaller files.",
        )
    row_keys = [
        set(_match_keys(Lead(phone=r["fields"]["phone"], email=r["fields"]["email"]))) for r in out["leads"]
    ]
    known = await _known_keys(db, user, set().union(*row_keys))
    seen: set[str] = set()
    rows = []
    for r, keys in zip(out["leads"], row_keys):
        duplicate = "existing" if keys & known else "file" if keys & seen else None
        seen |= keys
        rows.append(r | {"problems": _problems(r["fields"]), "duplicate": duplicate})
    log.info("lead.import_preview", extra={"rows": len(rows)})  # counts only: no customer data in logs
    return {"rows": rows}


async def import_leads(
    db: AsyncSession, user: User, rows: list[InternalLeadIn], extra_rejected: list[str] | None = None
) -> dict:
    """Bulk import, step 2: the rows the person kept become internal leads, theirs from the start.
    One transaction: either every lead is saved or none is (never a half-imported file)."""
    slugs = {r.category_slug for r in rows if r.category_slug}
    cat_ids = {}
    if slugs:
        cat_ids = dict(
            (await db.execute(select(Category.slug, Category.id).where(Category.slug.in_(slugs)))).all()
        )
    leads = [new_internal_lead(user, r, cat_ids.get(r.category_slug)) for r in rows]
    db.add_all(leads)
    await db.flush()
    went = await to_holder(db, user, leads)  # a buyer twice in the file is one person with two enquiries
    moved: dict[str, int] = {}  # colleague -> how many rows went to them (their buyer)
    for name in went.values():
        moved[name] = moved.get(name, 0) + 1
    for lead in leads:
        audit_service.record(
            db,
            actor=user,
            action="lead.created",
            entity_type="lead",
            entity_id=lead.id,
            after={"source": "internal", "assigned_to": lead.assigned_to, "imported": True},
        )
    audit_service.record(
        db,
        actor=user,
        action="lead.imported",
        entity_type="lead",
        after={"count": len(leads), "lead_ids": [x.id for x in leads]},
    )
    added = sorted({k for r in rows for k in r.extra})
    _audit_extra(db, user, added, extra_rejected or [], [x.id for x in leads])
    await db.commit()
    log.info("lead.imported", extra={"count": len(leads)})
    return {"created": len(leads), "lead_ids": [x.id for x in leads], "moved": moved}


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


async def _lead_for(db: AsyncSession, user: User, lead_id: int, lock: bool = False) -> Lead:
    # lock=True for changes: if two people take the same unassigned lead at once, the second waits,
    # then sees it is no longer unassigned and gets "not found" instead of silently overwriting.
    lead = await db.get(Lead, lead_id, with_for_update=lock, populate_existing=lock)
    if lead is None or not (_can_see_all(user) or lead.assigned_to in (None, user.id)):
        raise AppError(404, "not_found", "Lead not found.")
    return lead


def _lead_id(owner_id: str) -> int | None:
    """'7' and '007' -> 7. Anything else ('abc', '²', a number too big for the database) -> None."""
    if not (owner_id.isascii() and owner_id.isdigit()) or len(owner_id) > 10:
        return None
    n = int(owner_id)
    return n if 0 < n <= 2**31 - 1 else None  # leads.id is a database "integer"


def _clean_lead_id(owner_id: str) -> str:
    n = _lead_id(owner_id)
    return str(n) if n else owner_id  # a bad id stays as it is, and the access check then refuses it


async def _files_access(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    """Files on a lead (a visiting card, a price list): whoever can see the lead can see its files.
    Adding or asking to delete needs the lead to be yours (or leads.view_all), not just unassigned."""
    lead_id = _lead_id(owner_id)
    if "leads.view" not in effective_permissions(user) or lead_id is None:
        return False
    try:
        lead = await _lead_for(db, user, lead_id)
    except AppError:
        # Typed in by this user, then sent to the buyer's colleague (one buyer, one person): they may still add
        # the visiting card they picked in the same form, and see it
        lead = await db.get(Lead, lead_id)
        window = timedelta(minutes=cfg().leads.creator_file_minutes)
        return (
            lead is not None and lead.created_by == user.id and action == "add"
            and datetime.now(timezone.utc) - lead.created_at <= window
        )
    return action == "read" or lead.assigned_to == user.id or _can_see_all(user)


file_service.register_owner("lead", _files_access, clean=_clean_lead_id)


# ---------- Working a lead ----------
async def set_status(db: AsyncSession, user: User, lead_id: int, status: str, outcome: str = "") -> None:
    lead = await _lead_for(db, user, lead_id, lock=True)
    # Status rules: the timers (responded_at, resolved_at) must always match the status.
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
                409, "buyer_with_colleague", f"This buyer is with {other.name}. Ask them, or an admin can use Move.",
                {"user_id": other.id},
            )
    before = {"status": lead.status, "assigned_to": lead.assigned_to}
    now = datetime.now(timezone.utc)
    lead.status = status
    if status in ("contacted", "closed") and lead.responded_at is None:
        lead.responded_at = now  # stops the "respond" timer
    if status == "closed":
        lead.resolved_at = now  # stops the "resolve" timer
        lead.outcome = outcome or lead.outcome
    else:
        if before["status"] == "closed":
            # Re-opened (CR12, R4): a new resolve timer from now, and it may be reported again if that runs out
            # (level 2 = "not closed" already reported would otherwise keep it quiet for ever)
            lead.reopened_at = now
            lead.escalation_level = min(lead.escalation_level, 1)
        lead.resolved_at = None  # the "resolve" timer runs again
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
        await lead_person_service.join_holder(db, lead.person_id or lead.id, user)  # the buyer's free ones come along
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
        other = await lead_person_service.holder_of(db, pid, not_leads={x.id for x in every if x.assigned_to in (None, user.id)})
        if other is not None and other.id not in (user.id, target.id):
            raise AppError(409, "buyer_with_colleague", f"This buyer is with {other.name}: ask them, or an admin.")
    moving = [lead] + [
        x for x in every
        if x.id != lead.id and x.status != "closed" and x.assigned_to != target.id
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
            after={"assigned_to": target.id, "with_lead": lead.id} if x is not lead else {"assigned_to": target.id},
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
    await leads_hub_service.close_finished(db, user, sorted(tickets))  # the old holder's ticket, now empty, closes
    await db.commit()


async def counts(db: AsyncSession) -> dict[str, int]:
    rows = await db.execute(select(Lead.status, func.count()).group_by(Lead.status))
    return {s: n for s, n in rows.all()}


async def overdue_count(db: AsyncSession, now: datetime | None = None) -> int:
    """Open leads past their SLA deadline right now (the overview's "Needs you"). Every open lead, not a page:
    only the few columns sla() reads, so it stays light."""
    now = now or datetime.now(timezone.utc)
    holidays = await holiday_set(db, now.year - 1, now.year + 1)
    rows = await db.execute(
        select(Lead.status, Lead.created_at, Lead.reopened_at).where(Lead.status != "closed")
    )
    return sum(
        sla(SimpleNamespace(status=s, created_at=c, reopened_at=r), now, holidays)["sla_state"] == "overdue"  # type: ignore[arg-type]
        for s, c, r in rows.all()
    )


async def people_count(db: AsyncSession) -> int:
    """How many people sent the leads (group_contacts: same phone or email = one person), the number the Leads
    page lists. The same 5000 newest as contacts(), so the two always agree."""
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


# ---------- Escalation job ----------
@job("sla_check")
async def sla_check(db: AsyncSession, now: datetime | None = None) -> dict:
    """Tell the owner and admins once per breach (respond late, then resolve late). Safe to re-run:
    escalation_level remembers what was already reported."""
    now = now or datetime.now(timezone.utc)
    grace = timedelta(minutes=cfg().sla.escalate_after_minutes)
    holidays = await holiday_set(db, now.year - 1, now.year + 1)
    leads = (await db.scalars(select(Lead).where(Lead.status != "closed", Lead.escalation_level < 2))).all()
    managers = await notification_service.users_with(db, "leads.view_all")
    reported = 0
    for lead in leads:
        t = sla(lead, now, holidays)
        level, what = 0, ""
        if lead.status == "new" and lead.escalation_level < 1 and now > t["respond_due_at"] + grace:
            level, what = 1, "not answered"
        elif now > t["resolve_due_at"] + grace:
            level, what = 2, "not closed"
        if not level:
            continue
        # Late on the first (unlocked) read. Lock just this lead and look again before telling anyone: someone
        # may have logged a call or closed it this very moment (CR15). A lead being saved right now is skipped
        # and checked fresh next minute.
        fresh = await db.scalar(
            select(Lead)
            .where(Lead.id == lead.id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if fresh is None or fresh.status == "closed":
            continue
        # The same rules again, on the fresh row (a call logged meanwhile can turn "not answered" into "not closed")
        t = sla(fresh, now, holidays)
        level, what = 0, ""
        if fresh.status == "new" and fresh.escalation_level < 1 and now > t["respond_due_at"] + grace:
            level, what = 1, "not answered"
        elif fresh.escalation_level < 2 and now > t["resolve_due_at"] + grace:
            level, what = 2, "not closed"
        if not level:
            continue
        lead = fresh
        lead.escalation_level = level
        owner = await db.get(User, lead.assigned_to) if lead.assigned_to else None
        who = owner.name if owner else "nobody yet"
        if owner and owner.status != "active":
            owner = None  # disabled or removed: named in the bell, but not told (managers are active already)
        title, body = f"Lead {what} in time: {lead.name}", f"{t['sla_label']}. Owner: {who}."
        notification_service.notify(db, set(managers), "lead.sla_breach", title, body, "/admin/leads")
        if (
            owner and owner.id not in managers
        ):  # the owner can't open All Enquiries: their own lead page instead
            notification_service.notify(
                db, {owner.id}, "lead.sla_breach", title, body, f"/employee/contacts/{lead.id}"
            )
        log.warning("lead.sla_breach", extra={"lead_id": lead.id, "level": level})
        reported += 1
    return {"open_leads": len(leads), "escalated": reported}
