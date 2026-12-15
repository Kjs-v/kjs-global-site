"""The office TV screen: Super admin > Manage dashboard reads and saves what the TV shows, and the TV's numbers per
page (screen.manage for now; a connected TV's own key comes in a later step).

The shape is checked here (strict: true is not 1, "5" is not 5, unknown keys refused; numbers within their limits);
the version and the "at least one page" rule in screen_settings_service.save_settings.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from pydantic import BaseModel, Field, Strict, StrictBool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import modules
from app.core.config import settings
from app.core.config.ini import cfg
from app.core.database import get_db
from app.core.deps import CSRF_HEADER, client_ip, current_user, require_permission
from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.core.security import rate_key
from app.models.screen import ScreenDevice
from app.models.user import User
from app.services import (
    screen_data,
    screen_device_service,
    screen_events_service,
    screen_people_service,
    screen_sales,
    screen_settings_service,
    screen_support,
    screen_today,
)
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


# ---------- TV devices (Manage dashboard > TV devices) ----------


class ConnectIn(_Strict):
    code: Annotated[str, Field(max_length=20)]
    name: Annotated[str, Field(max_length=200)]


@router.get("/devices")
async def devices(_: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)):
    return await screen_device_service.list_devices(db)


@router.post("/devices")
async def connect(
    data: ConnectIn, user: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)
):
    """Connect the TV showing this code."""
    return await screen_device_service.activate(db, user, data.code, data.name)


@router.post("/devices/{device_id}/off")
async def switch_off(
    device_id: Annotated[int, Path(ge=1, le=2**31 - 1)],
    user: User = Depends(require_permission(MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    return await screen_device_service.switch_off(db, user, device_id)


# ---------- People (Manage dashboard > People: who shows in "Working on now") ----------


class PersonIn(_Strict):
    user_id: Annotated[int, Strict(), Field(ge=1, le=2**31 - 1)]
    show: StrictBool
    show_work: StrictBool


class PeopleIn(_Strict):
    people: list[PersonIn] = Field(max_length=1000)


@router.get("/people")
async def people(_: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)):
    return await screen_people_service.list_people(db)


@router.put("/people")
async def save_people(
    data: PeopleIn, user: User = Depends(require_permission(MANAGE)), db: AsyncSession = Depends(get_db)
):
    """Only the people whose switches changed."""
    return await screen_people_service.save_people(db, user, [p.model_dump() for p in data.people])


# ---------- The TV itself (tv_router: no login; a connected TV's key, or the super admin trying it) ----------
# The `screen` switch is checked here, not by the router's area(): a TV has no account. "admin" counts as on.

_SECURE = {"httponly": True, "samesite": "lax", "secure": settings.is_production}


def screen_running() -> None:
    """The TV routes' switch check (a TV has no account, so not area()): off = 404; admin counts as on."""
    if modules.level("screen") == "off":
        raise AppError(404, "module_off", "This page is not available yet.")


# The route checks (tests/test_modules.py) then see these routes belong to the screen area
screen_running.module = "screen"
tv_router = APIRouter(dependencies=[Depends(screen_running)])


def _set_key(response: Response, key: str) -> None:
    response.set_cookie(
        screen_device_service.DEVICE_COOKIE,
        key,
        max_age=screen_device_service.KEY_DAYS * 86400,
        path="/api/v1/screen",
        **_SECURE,
    )


async def viewer(request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> object:
    """A connected TV (its key cookie), else a logged-in person with screen.manage (to try the screen). Anything else
    (no key, a switched-off key, an ended login, someone without screen.manage): 401 not_connected, so a TV whose
    browser has some other login still shows a code."""
    key = request.cookies.get(screen_device_service.DEVICE_COOKIE)
    if key:
        device, renew = await screen_device_service.by_key(db, key)
        if device is not None:
            if renew:  # keep the cookie alive while the TV is in use
                _set_key(response, key)
            return device
    if request.cookies.get(settings.SESSION_COOKIE_NAME):
        try:
            user = await current_user(request, db)
        except AppError:
            user = (
                None  # a login that ended (an old one left in the TV's browser): the TV must still get a code
            )
        if user is not None and modules.visible(user, "screen") and MANAGE in effective_permissions(user):
            return user
    raise AppError(
        401, "not_connected", "This TV is not connected. Enter the code on it in Manage dashboard."
    )


@tv_router.post("/pair/start")
async def pair_start(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    """A new code to show on the TV; its secret goes in a cookie only this TV has."""
    if not request.headers.get(CSRF_HEADER):
        raise AppError(403, "csrf", "Missing request header.")
    code, secret, expires = await screen_device_service.start(db, rate_key(client_ip(request)))
    response.set_cookie(
        screen_device_service.PAIR_COOKIE,
        secret,
        max_age=screen_device_service.CODE_MINUTES * 60 + 600,
        path="/api/v1/screen/pair",
        **_SECURE,
    )
    return {"code": code, "expires_at": expires}


@tv_router.get("/pair/status")
async def pair_status(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    """waiting | expired (ask for a new code) | ready (the key is now this TV's cookie). The pairing cookie stays
    until it runs out: if this answer is lost, the TV asks again (screen_device_service.REPEAT)."""
    state, key = await screen_device_service.status(
        db, request.cookies.get(screen_device_service.PAIR_COOKIE)
    )
    if key:
        _set_key(response, key)
    return {"status": state}


@tv_router.get("/config")
async def tv_config(who: object = Depends(viewer), db: AsyncSession = Depends(get_db)):
    """What the TV needs to run: the super admin's choices (not the targets: they come with the Sales numbers) and
    the timings from screen.ini."""
    s = await screen_settings_service.get_settings(db)
    c = cfg().screen
    return {
        "name": who.name if isinstance(who, ScreenDevice) else None,
        "version": s["version"],
        **{k: s[k] for k in ("pages", "rotate_seconds", "popups", "popup_seconds", "panel")},
        **{k: getattr(c, k) for k in ("refresh_seconds", "popup_check_seconds", "count_up_ms")},
        **{k: getattr(c, k) for k in ("night_from", "night_to", "reload_at")},
        "timezone": cfg().app.timezone,  # the clock, night hours and the daily reload are office time
    }


# ---------- The TV's numbers, one answer per page (kept cache_seconds, the same for everyone) ----------


@tv_router.get("/today")
async def today(_: object = Depends(viewer), db: AsyncSession = Depends(get_db)):
    return await screen_data.cached("today", lambda: screen_today.build(db))


@tv_router.get("/sales")
async def sales(_: object = Depends(viewer), db: AsyncSession = Depends(get_db)):
    return await screen_sales.build(db)  # the counts are kept; the targets are read fresh


@tv_router.get("/support")
async def support(_: object = Depends(viewer), db: AsyncSession = Depends(get_db)):
    """{"off": true} when tickets are switched off: the TV skips this page."""
    return await screen_data.cached("support", lambda: screen_support.build(db))


@tv_router.get("/working")
async def working(_: object = Depends(viewer), db: AsyncSession = Depends(get_db)):
    """The "Working on now" list: the people shown, their status and the ticket they picked up. Not kept: it is
    short and should be up to date."""
    return await screen_people_service.working_now(db)


@tv_router.get("/popups")
async def popups(
    after: Annotated[int | None, Query(ge=0, le=2**31 - 1)] = None,
    _: object = Depends(viewer),
    db: AsyncSession = Depends(get_db),
):
    """The pop-ups after `after` (the last id the TV showed). Without it: only where to start (no old news)."""
    return await screen_events_service.for_tv(db, after)
