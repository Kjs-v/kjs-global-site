"""The home page's numbers (Admin > Website > Hero, "400+ tons per day"), and the website picture folders.

No active number: the home page leaves its numbers section out. The banner slides went at go-live (D10); their table
(hero_slides) and pictures (owner "website", id "hero") stay until a later clean-up after a backup.
Limits in config/site_ui.ini.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.models.hero import HeroStat
from app.models.user import User
from app.services import audit_service, file_service

FILE_OWNER, FILE_ID = "website", "hero"
# Website picture folders and who may upload to (and delete from) each: the hero's pictures and partner logos
# (showcase_service) need content.edit; client pack photos (site_builder_service) need website.layout
FOLDER_PERMISSION = {FILE_ID: "content.edit", "partners": "content.edit", "client-packs": "website.layout"}
FOLDERS = set(FOLDER_PERMISSION)
PICTURES = {"jpg", "jpeg", "png", "webp"}


# ---------- Pictures ----------
async def _files_access(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    if owner_id not in FOLDERS:
        return False  # only these folders exist
    return action == "read" or FOLDER_PERMISSION[owner_id] in effective_permissions(user)


async def _always_public(db: AsyncSession, owner_id: str) -> bool:
    return owner_id in FOLDERS


file_service.register_owner(FILE_OWNER, _files_access, public=_always_public, types=PICTURES, shrink=True)


def image_url(file_id: int) -> str:
    return f"/api/v1/public/files/{file_id}"


# ---------- Read ----------
def stat_out(s: HeroStat) -> dict:
    return {
        "id": s.id,
        "number": s.number,
        "label": s.label,
        "is_active": s.is_active,
        "sort_order": s.sort_order,
    }


async def for_admin(db: AsyncSession) -> dict:
    stats = (await db.scalars(select(HeroStat).order_by(HeroStat.sort_order, HeroStat.id))).all()
    return {"stats": [stat_out(x) for x in stats], "max_stats": cfg().site_ui.hero_max_stats}


async def public(db: AsyncSession) -> dict:
    """What the home page shows: the active numbers, within the limit. None: the home page leaves the section out."""
    stats = (
        await db.scalars(
            select(HeroStat)
            .where(HeroStat.is_active)
            .order_by(HeroStat.sort_order, HeroStat.id)
            .limit(cfg().site_ui.hero_max_stats)
        )
    ).all()
    return {"stats": [{"number": x.number, "label": x.label} for x in stats]}


# ---------- Write ----------
async def _active_count(db: AsyncSession, model, exclude_id: int | None) -> int:
    q = select(func.count()).select_from(model).where(model.is_active)
    if exclude_id is not None:
        q = q.where(model.id != exclude_id)
    return await db.scalar(q) or 0


def _switching_on(row, row_id: int | None, data: dict) -> bool:
    """True only when this save adds one more active row: a new active one, or off → on. Editing the text of a
    number that is already on never counts, so a lowered limit can't block fixing a typo."""
    if row_id is None:  # None = a new row (an id of 0 is a wrong id, never "new")
        return data.get("is_active", True)
    return bool(data.get("is_active")) and not row.is_active


def _need(data: dict, field: str, min_len: int, what: str) -> None:
    """Lengths checked after the text is cleaned: "   " passes a min_length check, then becomes ""."""
    if field in data and len(data[field]) < min_len:
        raise AppError(
            422, "too_short", f"The {what} needs at least {min_len} character{'s' if min_len > 1 else ''}."
        )


async def save_stat(db: AsyncSession, user: User, stat_id: int | None, data: dict) -> dict:
    s = await db.get(HeroStat, stat_id, with_for_update=True) if stat_id is not None else HeroStat()
    if s is None:
        raise AppError(404, "not_found", "Number not found.")
    _need(data, "number", 1, "number")
    _need(data, "label", 2, "label")
    limit = cfg().site_ui.hero_max_stats
    if _switching_on(s, stat_id, data) and await _active_count(db, HeroStat, stat_id) >= limit:
        raise AppError(422, "too_many_stats", f"At most {limit} numbers can be on. Switch one off first.")
    before = {k: getattr(s, k) for k in data} if stat_id is not None else None
    for k, v in data.items():
        setattr(s, k, v)
    s.updated_by = user.id
    if stat_id is None:
        db.add(s)
    await db.flush()
    audit_service.record(
        db,
        actor=user,
        action="hero_stat.saved",
        entity_type="hero_stat",
        entity_id=s.id,
        before=before,
        after={k: getattr(s, k) for k in data},
    )
    await db.commit()
    return stat_out(s)


async def delete_stat(db: AsyncSession, user: User, stat_id: int) -> None:
    s = await db.get(HeroStat, stat_id)
    if s is None:
        raise AppError(404, "not_found", "Number not found.")
    audit_service.record(
        db,
        actor=user,
        action="hero_stat.deleted",
        entity_type="hero_stat",
        entity_id=s.id,
        before={"number": s.number, "label": s.label},
    )
    await db.delete(s)
    await db.commit()
