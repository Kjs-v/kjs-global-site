"""Leave credits: the preview, running it now, the last run, and a special credit for many people. HR only."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.leave import SET_UP, any_hr, area_on
from app.core.database import get_db
from app.core.deps import require_permission
from app.core.errors import AppError
from app.models.user import User
from app.services.leave import credits

router = APIRouter()


@router.get("/runs/last")
async def last_run(_: User = Depends(any_hr), db: AsyncSession = Depends(get_db)):
    return await credits.last_run(db)


@router.get("/runs/preview", dependencies=SET_UP)
async def preview(db: AsyncSession = Depends(get_db)):
    return await credits.preview(db)


@router.post("/runs", dependencies=SET_UP)
async def run_now(db: AsyncSession = Depends(get_db)):
    """The daily run, now: only what is due and not given yet."""
    out = await credits.run(db)
    if "skipped" in out:
        raise AppError(422, "not_live", "Balances have not started yet: they start on the go-live date.")
    await db.commit()
    return out


class GrantIn(BaseModel):
    type_id: int
    days: Decimal = Field(max_digits=6, decimal_places=2)
    effective_on: date
    expires_on: date | None = None
    reason: str = Field(min_length=3, max_length=300)
    departments: list[str] = Field(default=[], max_length=50)  # empty = everyone
    key: str = Field(pattern=r"^[A-Za-z0-9-]{8,50}$")  # made once per form: a double click counts once

    @field_validator("reason", mode="before")
    @classmethod
    def trim(cls, v):
        return v.strip() if isinstance(v, str) else v


@router.post("/grants", dependencies=[Depends(area_on)])
async def grant(
    data: GrantIn,
    user: User = Depends(require_permission("leave.adjust")),
    db: AsyncSession = Depends(get_db),
):
    return await credits.grant(db, user, **data.model_dump())
