"""Super admin > Manage KJS Bot (bot.manage): its AI on or paused, extra instructions, daily limits, usage."""

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, Strict, StrictBool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission
from app.models.user import User
from app.services import bot_settings_service as svc

router = APIRouter()
MANAGE = "bot.manage"


def _num(name: str):
    lo, hi = svc.NUMBERS[name]
    return Annotated[int, Strict(), Field(ge=lo, le=hi)] | None


class SettingsIn(BaseModel):
    model_config = {"extra": "forbid"}

    version: Annotated[int, Strict(), Field(ge=0, le=2**31 - 1)]
    ai_on: StrictBool
    instructions: str = Field(max_length=20_000)  # the real limit: bot.ini ai_instructions_max
    per_person: _num("per_person")
    total: _num("total")


@router.get("/settings")
async def get_settings(_: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)):
    return await svc.page(db, datetime.now(timezone.utc))


@router.put("/settings")
async def save_settings(
    data: SettingsIn, user: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)
):
    body = data.model_dump()
    await svc.save(db, user, body, body.pop("version"))
    return await svc.page(db, datetime.now(timezone.utc))
