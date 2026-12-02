"""Website builder (Admin > Website builder). Admin routes need `website.layout` and the `website_builder` module;
the public routes are what the website reads (no login; they work with the module off: default order, no packs
hidden). Pack photos are uploaded with the normal files route (POST /files, owner_type "website", owner_id
"client-packs", is_public true)."""
from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission
from app.core.errors import AppError
from app.models.user import User
from app.schemas.common import OneLine
from app.services import site_builder_service

router = APIRouter()
public_router = APIRouter()
builder = require_permission("website.layout")


# ---------- Public (no login) ----------
@public_router.get("/site-layout")
async def public_layout(db: AsyncSession = Depends(get_db)):
    return await site_builder_service.public_layout(db)


@public_router.get("/client-packs")
async def public_packs(db: AsyncSession = Depends(get_db)):
    return await site_builder_service.public_packs(db)


# ---------- Pages ----------
class SectionIn(BaseModel):
    section: str = Field(min_length=1, max_length=40)
    is_active: bool


class PageIn(BaseModel):
    sections: list[SectionIn] = Field(min_length=1, max_length=40)


@router.get("/pages")
async def pages(_: User = Depends(builder), db: AsyncSession = Depends(get_db)):
    return await site_builder_service.layout_for_admin(db)


@router.put("/pages/{page}")
async def save_page(page: str, data: PageIn, user: User = Depends(builder), db: AsyncSession = Depends(get_db)):
    return await site_builder_service.save_page(db, user, page, [s.model_dump() for s in data.sections])


# ---------- Client packs ----------
class PackIn(BaseModel):
    name: OneLine = Field(min_length=2, max_length=80)  # the tunable limit (pack_name_max) is checked by the service
    client: OneLine = Field(default="", max_length=60)
    photo_file_id: int | None = None
    is_active: bool = True
    sort_order: int = Field(0, ge=0, le=10_000)


class PackPatchIn(BaseModel):
    name: OneLine | None = Field(default=None, min_length=2, max_length=80)
    client: OneLine | None = Field(default=None, max_length=60)
    photo_file_id: int | None = None  # null = remove the photo (the pack then isn't shown)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)


def _no_nulls(changes: dict) -> dict:
    for k, v in changes.items():  # a field can be changed, never set to nothing (except the photo)
        if v is None and k != "photo_file_id":
            raise AppError(422, "bad_value", f"{k} can't be empty.")
    return changes


@router.get("/packs")
async def packs(_: User = Depends(builder), db: AsyncSession = Depends(get_db)):
    return await site_builder_service.packs_for_admin(db)


@router.post("/packs", status_code=201)
async def add_pack(data: PackIn, user: User = Depends(builder), db: AsyncSession = Depends(get_db)):
    return await site_builder_service.save_pack(db, user, None, data.model_dump())


@router.patch("/packs/{pack_id}")
async def edit_pack(data: PackPatchIn, pack_id: int = Path(ge=1), user: User = Depends(builder), db: AsyncSession = Depends(get_db)):
    return await site_builder_service.save_pack(db, user, pack_id, _no_nulls(data.model_dump(exclude_unset=True)))


@router.delete("/packs/{pack_id}", status_code=204)
async def remove_pack(pack_id: int = Path(ge=1), user: User = Depends(builder), db: AsyncSession = Depends(get_db)):
    await site_builder_service.delete_pack(db, user, pack_id)
