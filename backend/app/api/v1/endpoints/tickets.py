"""Tickets (Leads & Task > Tasks & Track). Everyone logged in sees and works on tickets; the super admin
(tickets.manage) changes the settings and deletes tickets. The whole router is the "tickets" area (modules.ini)."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import current_user
from app.models.user import User
from app.services import ticket_settings_service

router = APIRouter()


@router.get("/settings")
async def get_settings(_: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """The words, lists, SLA hours and tabs every ticket screen uses (made with the starting values the first time)."""
    out = await ticket_settings_service.get_settings(db)
    await db.commit()  # keeps the row made on the first read
    return out
