"""The office TV screen: Super admin > Manage dashboard reads and saves what the TV shows, and the TV's numbers per
page (screen.manage for now; a connected TV's own key comes in a later step).

The shape is checked here (strict: true is not 1, "5" is not 5, unknown keys refused; numbers within their limits);
the version and the "at least one page" rule in screen_settings_service.save_settings.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, Strict, StrictBool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission
from app.models.user import User
from app.services import screen_data, screen_sales, screen_settings_service, screen_support, screen_today
from app.services.screen_settings_service import NUMBERS

router = APIRouter()
MANAGE = "screen.manage"


def _num(name: str):
    lo, hi = NUMBERS[name]
    return Annotated[int, Strict(), Field(ge=lo, le=hi)]


class _Strict(BaseModel):
    model_config = {"extra": "forbid"}


class PagesIn(_Strict):
    today: StrictBool
    sales: StrictBool
    support: StrictBool


class PopupsIn(_Strict):
    pc_locked: StrictBool
    p1: StrictBool
    site_down: StrictBool


class PanelIn(_Strict):
    show: StrictBool
    details: StrictBool
    breaks: StrictBool


class TargetsIn(_Strict):
    leads_month: _num("leads_month")
    orders_month: _num("orders_month")
    reply_on_time: _num("reply_on_time")
    solved_on_time: _num("solved_on_time")


class SettingsIn(_Strict):
    version: Annotated[int, Strict(), Field(ge=1, le=2**31 - 1)]
    pages: PagesIn
    rotate_seconds: _num("rotate_seconds")
    popups: PopupsIn
    popup_seconds: _num("popup_seconds")
    panel: PanelIn
    targets: TargetsIn


@router.get("/settings")
async def get_settings(_: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)):
    """What the TV shows, with the version a save must name (made with the starting values the first time)."""
    out = await screen_settings_service.get_settings(db)
    await db.commit()  # keeps the row made on the first read
    return out


@router.put("/settings")
async def save_settings(
    data: SettingsIn,
    user: User = Depends(require_permission(MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    body = data.model_dump()
    version = body.pop("version")
    return await screen_settings_service.save_settings(db, user, body, version)


# ---------- The TV's numbers, one answer per page (kept cache_seconds, the same for everyone) ----------


@router.get("/today")
async def today(_: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)):
    return await screen_data.cached("today", lambda: screen_today.build(db))


@router.get("/sales")
async def sales(_: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)):
    return await screen_sales.build(db)  # the counts are kept; the targets are read fresh


@router.get("/support")
async def support(_: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)):
    """{"off": true} when tickets are switched off: the TV skips this page."""
    return await screen_data.cached("support", lambda: screen_support.build(db))
