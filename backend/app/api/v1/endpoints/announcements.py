"""Announcements to all staff: sending and results need announcements.send; reading one is for whoever it was sent to
(checked in the service). The whole router is behind the `announcements` area."""

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.models.user import User
from app.services import announcement_service as svc

router = APIRouter()
MAX_ID = 2**31 - 1
ID = Path(ge=1, le=MAX_ID)


class SendIn(BaseModel):
    model_config = {"extra": "forbid"}

    title: str = Field(max_length=1000)  # the real limits: announcements.ini (checked in the service)
    body: str = Field(max_length=50_000)
    kind: Literal["read", "ack"]
    email: StrictBool
    send_key: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9-]+$")


@router.get("")
async def page(
    before: int | None = Query(default=None, ge=1, le=MAX_ID),
    user: User = Depends(require_permission(svc.SEND)),
    db: AsyncSession = Depends(get_db),
):
    return await svc.page(db, user, before)


@router.post("")
async def send(
    data: SendIn, user: User = Depends(require_permission(svc.SEND)), db: AsyncSession = Depends(get_db)
):
    return await svc.send(db, user, data.title, data.body, data.kind, data.email, data.send_key)


@router.get("/{announcement_id}/people")
async def people(
    announcement_id: int = ID,
    user: User = Depends(require_permission(svc.SEND)),
    db: AsyncSession = Depends(get_db),
):
    return await svc.people(db, user, announcement_id)


@router.get("/{announcement_id}")
async def get_one(
    announcement_id: int = ID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await svc.get(db, user, announcement_id)


@router.post("/{announcement_id}/read")
async def read(
    announcement_id: int = ID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await svc.mark(db, user, announcement_id)


@router.post("/{announcement_id}/ack")
async def ack(
    announcement_id: int = ID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await svc.mark(db, user, announcement_id, ack=True)
