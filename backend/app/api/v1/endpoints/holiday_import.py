"""Holidays page: upload an Excel / CSV file. Adding one by one is in admin.py. No module switch, as there."""

from datetime import date

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.admin import HolidayIn
from app.core.config.ini import cfg
from app.core.database import get_db
from app.core.deps import require_permission
from app.core.errors import AppError
from app.models.user import User
from app.services import holiday_import

router = APIRouter()


class HolidayRowOut(BaseModel):
    text: str  # the date as the file has it
    day: date | None
    name: str
    skip: str  # why it will not be added; "" = it will
    past: bool


@router.post("/holidays/import/preview", response_model=list[HolidayRowOut])
async def preview(
    file: UploadFile = File(...),
    _: User = Depends(require_permission("calendar.edit")),
    db: AsyncSession = Depends(get_db),
):
    """Step 1: read and check every row. Nothing is saved."""
    max_mb = cfg().holidays.import_max_mb  # config/holidays.ini
    data = await file.read(max_mb * 1024 * 1024 + 1)
    if len(data) > max_mb * 1024 * 1024:
        raise AppError(413, "too_big", f"Max {max_mb} MB for a holiday file.")
    return await holiday_import.preview(db, file.filename or "", data)


class HolidaysIn(BaseModel):
    holidays: list[HolidayIn] = Field(min_length=1)

    @field_validator("holidays", mode="before")  # before each row is parsed: a huge list is refused at once
    @classmethod
    def not_too_many(cls, v):
        limit = cfg().holidays.import_max_rows
        if isinstance(v, list) and len(v) > limit:
            raise ValueError(f"At most {limit} holidays in one upload.")
        return v


@router.post("/holidays/import", status_code=201)
async def save(
    data: HolidaysIn,
    user: User = Depends(require_permission("calendar.edit")),
    db: AsyncSession = Depends(get_db),
):
    """Step 2: the good rows, saved together (all or none)."""
    return await holiday_import.save(db, user, [(h.day, h.name) for h in data.holidays])
