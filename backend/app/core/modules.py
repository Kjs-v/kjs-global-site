"""Portal areas switched on and off for phased releases (config/modules.ini).

Each area is `on` (everyone), `admin` (admins only, to try it on the live site first) or `off` (nobody).
Off hides an area; it never deletes data. Leads, tasks, My day, profile, approvals, users and settings
have no switch.

- Routes:  `dependencies=[Depends(require_module("order_boards"))]`  -> 404 `module_off` when hidden.
- Screens: `/auth/me` sends `modules` ({area: true/false}) already worked out for the person.
- Jobs:    `@job("board_alerts", module="order_boards")` is skipped only when the area is `off`.
- Links:   `area_of_link("/employee/order-boards/X")` -> "order_boards" (notifications, emails).
"""

import logging

from fastapi import Depends
from sqlalchemy import select

from app.core.config import settings
from app.core.config.ini import cfg
from app.core.config.ini_modules import ModulesIni
from app.core.database import AsyncSessionLocal
from app.core.deps import current_user
from app.core.errors import AppError
from app.models.user import User

log = logging.getLogger(__name__)
AREAS = tuple(ModulesIni.model_fields)

# Portal pages of each area (the start of the link). Used for notification and email links.
AREA_PAGES = {
    "batches": ("/employee/batches", "/admin/auto-assign"),
    "order_boards": ("/employee/order-boards", "/admin/order-boards"),
    # Holidays are not here: ticket reminders and board deadlines need them, attendance on or off (always on)
    "attendance": ("/employee/attendance", "/employee/leave-approvals", "/admin/team-attendance"),
    "website_admin": ("/admin/products", "/admin/website", "/admin/koko"),
    "analytics": ("/admin/analytics",),
    "alerts": ("/admin/alerts",),
    "audit": ("/admin/audit",),
    "chat": ("/employee/chat",),
    "site_insights": (),  # no page of its own: a tab on Reports (/admin/analytics)
    "monitoring": ("/admin/monitoring", "/employee/monitoring"),
    "breaks": (),  # no page of its own: a button on the attendance page
    "meetings": ("/employee/meetings",),  # also a button on the attendance page
    "website_builder": ("/admin/website-builder",),
    "roles": ("/admin/settings/roles",),
    "people": ("/admin/people",),  # Employees › Team (also opened from the attendance page's bottom bar)
    "tickets": ("/employee/tasks", "/admin/ticket-settings"),  # Tasks & Track is the ticket list
    "bot_ai": (),  # no page of its own: KJS Bot answers plain sentences, in its chat
    "screen": ("/screen", "/admin/screen"),  # the office TV and Super admin > Manage dashboard
    "lead_harvest": ("/admin/lead-harvest",),
    "lead_agent": (),  # no page of its own: a filter and a status line on the records pages
}
# Who owns a stored file -> its area (user photos have no area: always on)
AREA_OF_FILE_OWNER = {
    "board": "order_boards",
    "product": "website_admin",
    "website": "website_admin",
    "ticket": "tickets",
    "chat": "chat",
    "leave": "attendance",  # a leave request's documents
    "chat_draft": "chat",  # a chat file not sent yet (chat_files.py)
}
# A folder of an owner that belongs to another area: client pack photos follow the Website builder's switch
AREA_OF_FILE_FOLDER = {("website", "client-packs"): "website_builder"}


def area_of_file(owner_type: str, owner_id: str) -> str | None:
    """The area a stored file belongs to (its folder's, else its owner's); None = always on (user photos)."""
    return AREA_OF_FILE_FOLDER.get((owner_type, owner_id), AREA_OF_FILE_OWNER.get(owner_type))


def level(area: str) -> str:
    return getattr(cfg().modules, area)


def visible(user: User, area: str | None) -> bool:
    """Can this person use the area? `None` = no area (always on)."""
    if area is None:
        return True
    lv = level(area)
    return lv == "on" or (lv == "admin" and user.role == "admin")


async def visible_by_id(user_id: int, area: str) -> bool:
    """visible() for code that has only the user id (the chat WebSocket). Reads the role only for `admin`,
    with its own short DB session (an open chat connection must not hold one)."""
    lv = level(area)
    if lv != "admin":
        return lv == "on"
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.role).where(User.id == user_id)) == "admin"


def visible_to(user: User) -> dict[str, bool]:
    # bot_ai also needs its key: without it the page must not say "ask in your own words"
    return {a: visible(user, a) for a in AREAS} | {
        "bot_ai": visible(user, "bot_ai") and bool(settings.STAFF_BOT_KEY)
    }


def running(area: str) -> bool:
    """Background work of an area runs unless it is `off` (with `admin`, admins can test it fully)."""
    return level(area) != "off"


def area_of_link(link: str) -> str | None:
    for area, pages in AREA_PAGES.items():
        if any(link == p or link.startswith(p + "/") or link.startswith(p + "?") for p in pages):
            return area
    return None


def link_for(user: User, link: str) -> str:
    """The link if the person may open it, else "" (the text of the notification still shows)."""
    return link if link and visible(user, area_of_link(link)) else ""


def require_visible(user: User, area: str | None) -> None:
    """404 `module_off` when the area is hidden from this person (same answer as a missing page)."""
    if not visible(user, area):
        log.info("module.hidden", extra={"area": area})  # not "module": Python's log records use that name
        raise AppError(404, "module_off", "This part of the portal isn't available yet.", {"module": area})


def require_module(area: str):
    """Route dependency: 404 `module_off` when the area is hidden from this person."""
    if area not in AREAS:
        raise ValueError(f"unknown area {area!r}")  # a typo in the code fails at start-up, not later

    async def checker(user: User = Depends(current_user)) -> User:
        require_visible(user, area)
        return user

    checker.module = area  # read by the route map test
    return checker


def area(name: str) -> list:
    """For `dependencies=` on a route or a whole router: it belongs to this portal area."""
    return [Depends(require_module(name))]
