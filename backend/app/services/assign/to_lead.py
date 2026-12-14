"""Make a lead: a worked buyer record becomes an internal lead of the person who worked it."""

import zlib
from datetime import datetime, timezone

from pydantic import ValidationError
from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.outcomes import WASTE
from app.models.batch import Batch, BuyerRecord
from app.models.catalog import Category
from app.models.lead import Lead
from app.models.user import User
from app.schemas.lead import InternalLeadIn
from app.services import audit_service
from app.services.assign._common import _phone, _same_phone
from app.services.leads import intake


# ---------- Make a lead ----------
async def make_lead(db: AsyncSession, user: User, record_id: int) -> dict:
    """A worked record (a real result, not waste) becomes an internal lead of the person who worked it, so it joins
    the leads flow. Once only: the record keeps the lead's id."""
    r = await db.get(BuyerRecord, record_id)
    batch = await db.get(Batch, r.batch_id, with_for_update=True) if r and r.batch_id else None
    if r is None or batch is None or batch.user_id != user.id:
        raise AppError(404, "not_found", "Record not found.")
    r = await db.scalar(
        select(BuyerRecord)
        .where(BuyerRecord.id == record_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if r.batch_id != batch.id:
        raise AppError(409, "taken_back", "This record was taken back and is no longer yours.")
    if r.lead_id:
        raise AppError(409, "already_lead", "This record is already a lead.", {"lead_id": r.lead_id})
    if r.status not in ("done", "call_back") or not r.result or r.result in WASTE or r.result == "no_reply":
        # No reply: nobody spoke to the buyer, so there is no conversation to stand for consent
        raise AppError(
            409,
            "not_worked",
            "Give it a result first (someone answered; not spam, wrong number and the like).",
        )
    if not r.phone.strip():  # every lead needs a phone (the lead form's rule)
        raise AppError(422, "no_contact", "This record has no phone: add one on the New lead form instead.")
    # The same checks as every other lead (phone required and valid, a real email, a one-line name)
    try:
        data = InternalLeadIn(
            name=(r.contact_name.strip() or r.company.strip())[:120],
            company=r.company.strip(),
            email=r.email.strip() or None,
            phone=r.phone.strip(),
            country=r.country.strip(),
            # The person's own note first: if old notes are long, they are what gets cut, never the newest note
            message="\n".join(
                x
                for x in (
                    f"Call back on {r.call_back_on:%d %b %Y}"
                    if r.call_back_on
                    else "",  # kept: its bell stops here
                    f"Note: {r.outcome}" if r.outcome else "",
                    r.notes.strip(),
                )
                if x
            )[:4000],
        )
    except ValidationError as e:
        bad = sorted({str(x["loc"][0]) for x in e.errors() if x.get("loc")})
        raise AppError(
            422,
            "lead_form",
            "Some of this record's details aren't valid for a lead: use the New lead form.",
            {"fields": bad},
        ) from None
    # Already a lead (open, any owner)? The same email (any case) or the same phone (the import's rule): never a
    # second lead for one buyer; the person adds to the existing one. One make-a-lead at a time (until commit), so
    # two people clicking for the same buyer at once can't both find nothing and both add one.
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(b"make_lead")})
    email = (data.email or "").strip().lower()
    digits = func.regexp_replace(
        func.regexp_replace(func.replace(Lead.phone, "(0)", ""), r"\D", "", "g"), "^00", ""
    )
    mine, _ = _phone(data.phone)
    conds = [func.right(digits, 10) == mine[-10:]] if len(mine) >= 6 else []
    if email:
        conds.append(func.lower(func.trim(Lead.email)) == email)
    if conds:
        for lid, lphone, lemail in (
            await db.execute(
                select(Lead.id, Lead.phone, Lead.email).where(or_(*conds), Lead.status != "closed")
            )
        ).all():
            same_mail = bool(email) and (lemail or "").strip().lower() == email
            if same_mail or _same_phone(data.phone, "", lphone, ""):
                raise AppError(
                    409,
                    "lead_exists",
                    f"This buyer is already lead #{lid}: add your note there.",
                    {"lead_id": lid},
                )
    category_id = (
        await db.scalar(select(Category.id).where(Category.slug == r.category)) if r.category else None
    )
    lead = intake.new_internal_lead(user, data, category_id)
    db.add(lead)
    await db.flush()
    await intake.to_holder(db, user, [lead])  # tie it to the buyer's closed enquiries (one buyer, one person)
    # It is a lead now: finished here, out of the call-back and take-back flows, never handed to anyone else
    r.lead_id, r.status = lead.id, "done"
    r.call_back_on = r.call_back_rang_on = r.call_back_warned_on = None
    r.done_at = r.done_at or datetime.now(timezone.utc)
    audit_service.record(
        db,
        actor=user,
        action="lead.created",
        entity_type="lead",
        entity_id=lead.id,
        after={"source": "internal", "assigned_to": user.id, "from_record": r.id, "result": r.result},
    )
    await db.commit()
    return {"lead_id": lead.id}
