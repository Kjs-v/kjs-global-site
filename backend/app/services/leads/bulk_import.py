"""Bulk import: each row of an Excel / CSV file becomes an internal lead (preview, then save)."""

import asyncio

from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.catalog import Category
from app.models.lead import Lead
from app.models.user import User
from app.schemas.lead import InternalLeadIn
from app.services import audit_service, lead_reader
from app.services.leads._common import _match_keys, _visible, log
from app.services.leads.intake import _audit_extra, new_internal_lead, to_holder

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
