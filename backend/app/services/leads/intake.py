"""New leads: from the website / Koko, typed in by staff (internal), and tying new leads to their buyer's
holder; reading a lead file for the New internal lead form."""

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.rate_limit import lead_limiter
from app.models.catalog import Category, Product
from app.models.lead import Lead
from app.models.user import User
from app.schemas.lead import ChatMessage, InternalLeadFormIn, InternalLeadIn, LeadIn, LeadOut
from app.services import (
    audit_service,
    content_service,
    koko_service,
    lead_person_service,
    lead_reader,
    notification_service,
)
from app.services.leads._common import log
from app.services.leads.listing import list_for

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
