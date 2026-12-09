"""The home page's numbers (Admin > Website > Hero). Admin routes need `content.edit`; the public route is what the
home page reads (no login). (The banner slides went at go-live, D10.)"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission
from app.core.errors import AppError
from app.models.user import User
from app.schemas.common import OneLine
from app.services import hero_service

router = APIRouter()
public_router = APIRouter()
editor = require_permission("content.edit")


@public_router.get("")
async def public_hero(db: AsyncSession = Depends(get_db)):
    return await hero_service.public(db)


@router.get("")
async def hero_admin(_: User = Depends(editor), db: AsyncSession = Depends(get_db)):
    return await hero_service.for_admin(db)


def _no_nulls(changes: dict) -> dict:
    for k, v in changes.items():  # a field can be changed or emptied (""), never set to nothing
        if v is None:
            raise AppError(422, "bad_value", f"{k} can't be empty.")
    return changes


class StatIn(BaseModel):
    number: OneLine = Field(min_length=1, max_length=12)
    label: OneLine = Field(min_length=2, max_length=60)
    is_active: bool = True
    sort_order: int = 0


class StatPatchIn(BaseModel):
    number: OneLine | None = Field(default=None, min_length=1, max_length=12)
    label: OneLine | None = Field(default=None, min_length=2, max_length=60)
    is_active: bool | None = None
    sort_order: int | None = None


@router.post("/stats", status_code=201)
async def add_stat(data: StatIn, user: User = Depends(editor), db: AsyncSession = Depends(get_db)):
    return await hero_service.save_stat(db, user, None, data.model_dump())


@router.patch("/stats/{stat_id}")
async def edit_stat(
    stat_id: int, data: StatPatchIn, user: User = Depends(editor), db: AsyncSession = Depends(get_db)
):
    return await hero_service.save_stat(db, user, stat_id, _no_nulls(data.model_dump(exclude_unset=True)))


@router.delete("/stats/{stat_id}", status_code=204)
async def remove_stat(stat_id: int, user: User = Depends(editor), db: AsyncSession = Depends(get_db)):
    await hero_service.delete_stat(db, user, stat_id)
