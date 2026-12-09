"""Website builder (Admin > Website builder, permission website.layout; uiRestructUpdate.md 6.2).

Pages: which sections a page CAN show is code (PAGES: each section is a component on the website); the admin
chooses their order and switches each on or off. The website reads the result from /public/site-layout.
The layout always works: no rows for a page, the module switched off, or a section added in code later (not in the
table yet) all fall back to the default order in PAGES, and a row for a section the code no longer has is ignored.

Client packs: the packs we make for clients (home carousel, "Packs we make" grid). Photos are public files of
owner "website", folder "client-packs" (hero_service.FOLDER_PERMISSION). A pack without a live photo isn't shown.
Limits in config/website_builder.ini.
"""

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.catalog import Category
from app.models.file import StoredFile
from app.models.site_builder import ClientPack, SiteSection
from app.models.user import User
from app.services import audit_service
from app.services.catalog_service import hidden_slugs
from app.services.hero_service import FILE_OWNER, image_url

PACK_FOLDER = "client-packs"
CLIENT_MAX = 60  # the column's size (a safety limit, not a tunable)

# The sections each page can show, in their default order. Adding one here shows it on the site at the end of the
# page (on) until an admin moves it; the migration seeded these rows (0042).
PAGES: dict[str, tuple[str, ...]] = {
    "home": ("home_hero", "stats", "offer_line"),
    "products": ("product_tabs", "featured_ring", "category_tiles", "product_lists", "client_packs"),
    "category": ("product_tabs", "product_list", "client_packs"),
    "product": ("product_intro", "type_nav", "pack_picker", "moq_flow", "enquiry"),
    "private_label": ("product_tabs", "label_demo", "label_route", "enquiry"),
}


# ---------- Pages ----------
def _merge(page: str, rows: list[SiteSection]) -> list[dict]:
    """The page's sections in order: the saved rows the code still knows, then any section the code added since
    (on, at the end)."""
    known = PAGES[page]
    ordered = sorted((r for r in rows if r.section in known), key=lambda r: (r.sort_order, r.id))
    seen = {r.section for r in ordered}
    out = [{"section": r.section, "is_active": r.is_active} for r in ordered]
    out += [{"section": s, "is_active": True} for s in known if s not in seen]
    return out


async def _rows(db: AsyncSession, page: str | None = None) -> list[SiteSection]:
    q = select(SiteSection)
    if page:
        q = q.where(SiteSection.page == page)
    return list((await db.scalars(q)).all())


def _published() -> bool:
    """Visitors get what the builder saved only when its area is "on". "admin" (try it first) and "off" give them
    the defaults: the public website can't tell an admin from a visitor."""
    return cfg().modules.website_builder == "on"


async def public_layout(db: AsyncSession) -> dict[str, list[str]]:
    """Every page's sections that are on, in order. The area not on: the default order (nothing hidden)."""
    if not _published():
        return {page: list(sections) for page, sections in PAGES.items()}
    rows = await _rows(db)
    by_page: dict[str, list[SiteSection]] = {}
    for r in rows:
        by_page.setdefault(r.page, []).append(r)
    return {
        page: [s["section"] for s in _merge(page, by_page.get(page, [])) if s["is_active"]] for page in PAGES
    }


async def layout_for_admin(db: AsyncSession) -> dict:
    rows = await _rows(db)
    by_page: dict[str, list[SiteSection]] = {}
    for r in rows:
        by_page.setdefault(r.page, []).append(r)
    return {"pages": {page: _merge(page, by_page.get(page, [])) for page in PAGES}}


async def save_page(db: AsyncSession, user: User, page: str, sections: list[dict]) -> dict:
    """The page's new order and on/off. Every section the page can show, each exactly once; at least one on."""
    if page not in PAGES:
        raise AppError(404, "not_found", "Page not found.")
    known = PAGES[page]
    names = [s["section"] for s in sections]
    unknown = [n for n in names if n not in known]
    if unknown:
        raise AppError(
            422, "unknown_section", f"This page has no section {unknown[0]}.", {"unknown": unknown}
        )
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise AppError(422, "repeated_section", f"{twice[0]} is listed twice.", {"repeated": twice})
    missing = [n for n in known if n not in names]
    if missing:
        # Every section, on or off: a forgotten one would otherwise come back on at the end
        raise AppError(
            422,
            "missing_section",
            f"{missing[0]} is missing: list every section (switch it off to hide it).",
            {"missing": missing},
        )
    if not any(s["is_active"] for s in sections):
        raise AppError(422, "empty_page", "Keep at least one section on: a page can't be empty.")
    # Two admins saving the same page at once: the second waits for the first (a lock on the page's name, so it
    # also works on the first save, when no row exists yet to lock); then its rows are read fresh
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"site_page:{page}"})
    existing = {
        r.section: r
        for r in (
            await db.scalars(select(SiteSection).where(SiteSection.page == page).with_for_update())
        ).all()
    }
    before = [s for s in _merge(page, list(existing.values()))]
    for i, s in enumerate(sections):
        row = existing.get(s["section"])
        if row is None:
            row = SiteSection(page=page, section=s["section"])
            db.add(row)
        row.sort_order, row.is_active, row.updated_by = i, s["is_active"], user.id
    await db.flush()
    after = [{"section": s["section"], "is_active": s["is_active"]} for s in sections]
    audit_service.record(
        db,
        actor=user,
        action="site_page.saved",
        entity_type="site_page",
        entity_id=page,
        before={"sections": before},
        after={"sections": after},
    )
    await db.commit()
    return {"page": page, "sections": after}


# ---------- Client packs ----------
async def _check_photo(db: AsyncSession, file_id: int | None) -> int | None:
    if file_id is None:
        return None
    ok = await db.scalar(
        select(StoredFile.id).where(
            StoredFile.id == file_id,
            StoredFile.owner_type == FILE_OWNER,
            StoredFile.owner_id == PACK_FOLDER,
            StoredFile.is_public.is_(True),
            StoredFile.deleted_at.is_(None),
        )
    )
    if not ok:
        raise AppError(422, "bad_image", "The photo was not found. Please upload it again.")
    return file_id


async def _live_photos(db: AsyncSession, rows) -> set[int]:
    """Photos that still pass the same rules as when the pack was saved: this folder, public, not deleted. One that
    fails later hides its pack, never shows a broken picture."""
    ids = {r.photo_file_id for r in rows if r.photo_file_id}
    if not ids:
        return set()
    return set(
        (
            await db.scalars(
                select(StoredFile.id).where(
                    StoredFile.id.in_(ids),
                    StoredFile.owner_type == FILE_OWNER,
                    StoredFile.owner_id == PACK_FOLDER,
                    StoredFile.is_public.is_(True),
                    StoredFile.deleted_at.is_(None),
                )
            )
        ).all()
    )


def pack_out(p: ClientPack, live: set[int] | None = None) -> dict:
    photo = p.photo_file_id if p.photo_file_id and (live is None or p.photo_file_id in live) else None
    return {
        "id": p.id,
        "name": p.name,
        "client": p.client,
        "photo_file_id": photo,
        "photo": image_url(photo) if photo else None,
        "category_id": p.category_id,
        "is_active": p.is_active,
        "sort_order": p.sort_order,
    }


async def packs_for_admin(db: AsyncSession) -> dict:
    rows = (await db.scalars(select(ClientPack).order_by(ClientPack.sort_order, ClientPack.id))).all()
    live = await _live_photos(db, rows)
    s = cfg().website_builder
    cats = (
        await db.execute(
            select(Category.id, Category.name, Category.is_active).order_by(
                Category.sort_order, Category.name
            )
        )
    ).all()
    return {
        "packs": [pack_out(p, live) for p in rows],
        "max_packs": s.client_packs_max,
        "name_max": s.pack_name_max,
        "client_max": CLIENT_MAX,  # the screen uses these (frontend keeps no second copy)
        "categories": [{"id": i, "name": n, "is_active": a} for i, n, a in cats],
    }


async def public_packs(db: AsyncSession) -> list[dict]:
    """The packs on, with a live photo, in order (at most client_packs_max). The area not on: none. A pack of a category
    that is switched off is left out; `category` is its category's slug (None = general)."""
    if not _published():
        return []
    rows = (
        await db.execute(
            select(ClientPack, Category.slug)
            .outerjoin(Category, Category.id == ClientPack.category_id)
            # hidden_slugs: switched off, or inside a parent that is (the rule products and
            # categories use). General packs have no slug: `slug NOT IN` alone would drop them all
            .where(
                ClientPack.is_active,
                or_(ClientPack.category_id.is_(None), Category.slug.not_in(await hidden_slugs(db))),
            )
            .order_by(ClientPack.sort_order, ClientPack.id)
        )
    ).all()
    live = await _live_photos(db, [p for p, _ in rows])
    shown = [(p, slug) for p, slug in rows if p.photo_file_id in live]
    return [
        {"name": p.name, "client": p.client, "photo": image_url(p.photo_file_id), "category": slug}
        for p, slug in shown[: cfg().website_builder.client_packs_max]
    ]


async def save_pack(db: AsyncSession, user: User, pack_id: int | None, data: dict) -> dict:
    """New pack: every field. Edit: only the fields in `data` change (none: nothing changes, no audit row). A field
    can be changed, never set to nothing, except the photo (no photo = the pack isn't shown)."""
    for k, v in data.items():
        if v is None and k not in ("photo_file_id", "category_id"):
            raise AppError(422, "bad_value", f"{k} can't be empty.")
    new = pack_id is None  # an id of 0 is a (missing) pack, never "new"
    p = ClientPack() if new else await db.get(ClientPack, pack_id, with_for_update=True)
    if p is None:
        raise AppError(404, "not_found", "Pack not found.")
    if not new and not data:
        return pack_out(p, await _live_photos(db, [p]))  # an empty edit: nothing to save, nothing to audit
    s = cfg().website_builder
    # Lengths are checked here, after the text is trimmed (a fixed max_length on the field ran before trimming)
    if "name" in data:
        if len(data["name"]) < 2:
            raise AppError(422, "too_short", "The pack name needs at least 2 characters.")
        if len(data["name"]) > s.pack_name_max:
            raise AppError(422, "too_long", f"The pack name can have at most {s.pack_name_max} characters.")
    if "client" in data and len(data["client"]) > CLIENT_MAX:
        raise AppError(422, "too_long", f"The client name can have at most {CLIENT_MAX} characters.")
    if "photo_file_id" in data:
        data["photo_file_id"] = await _check_photo(db, data["photo_file_id"])
    if data.get("category_id") is not None and await db.get(Category, data["category_id"]) is None:
        raise AppError(422, "bad_category", "That category doesn't exist.")
    switching_on = data.get("is_active", True) if new else bool(data.get("is_active")) and not p.is_active
    if switching_on:
        # Two packs switched on at once: the second waits, then counts the first (never past the limit)
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtext('client_packs.on'))"))
        q = select(func.count()).select_from(ClientPack).where(ClientPack.is_active)
        if not new:
            q = q.where(ClientPack.id != pack_id)
        if (await db.scalar(q) or 0) >= s.client_packs_max:
            raise AppError(
                422, "too_many_packs", f"At most {s.client_packs_max} packs can be on. Switch one off first."
            )
    before = None if new else {k: getattr(p, k) for k in data}
    for k, v in data.items():
        setattr(p, k, v)
    p.updated_by = user.id
    if new:
        db.add(p)
    try:
        await db.flush()
    except IntegrityError as e:
        # The category was deleted between the check above and this save (only possible in the database itself
        # today: Admin has no category delete). No lock on purpose: one would deadlock with a category delete.
        await db.rollback()
        if "fk_client_packs_category_id" in str(e.orig):
            raise AppError(422, "bad_category", "That category doesn't exist.") from e
        raise
    audit_service.record(
        db,
        actor=user,
        action="client_pack.saved",
        entity_type="client_pack",
        entity_id=p.id,
        before=before,
        after={k: getattr(p, k) for k in data},
    )
    await db.commit()
    return pack_out(p, await _live_photos(db, [p]))


async def delete_pack(db: AsyncSession, user: User, pack_id: int) -> None:
    p = await db.get(ClientPack, pack_id, with_for_update=True)
    if p is None:
        raise AppError(404, "not_found", "Pack not found.")
    audit_service.record(
        db,
        actor=user,
        action="client_pack.deleted",
        entity_type="client_pack",
        entity_id=p.id,
        before={"name": p.name, "client": p.client},
    )
    await db.delete(p)
    await db.commit()
