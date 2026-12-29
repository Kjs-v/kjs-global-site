"""The page of the portal where something is done that KJS Bot does not do itself: it answers with a link to it."""

from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.modules import area_of_link, running, visible
from app.core.permissions import effective_permissions
from app.models.user import User
from app.services.bot_action import Action

LEADS = ("leads.view", "leads.view_all", "leads.assign")

# What the AI picks from -> (link, the permissions of which one is needed; none = everyone).
# The same rules as the menu (frontend shells/portal/nav.ts PAGES): tests/test_bot_covers.py compares them.
PAGES: dict[str, tuple[str, tuple[str, ...]]] = {
    "Today": ("/employee/dashboard", ()),
    "Attendance": ("/employee/attendance", ()),
    "Leave approvals": ("/employee/leave-approvals", ()),
    "Meetings": ("/employee/meetings", ()),
    "Tasks & Track": ("/employee/tasks", ()),
    "Chat": ("/employee/chat", ()),
    "My profile": ("/employee/me", ()),
    "My order boards": ("/employee/order-boards", ()),
    "Leads": ("/employee/leads", LEADS),
    "My batches": ("/employee/batches", ("leads.view",)),
    "Lead finder": ("/admin/lead-harvest/prospects", ("harvest.view",)),
    "Lead auto-assign": ("/admin/auto-assign", ("assign.manage",)),
    "Approvals": (
        "/admin/approvals",
        ("staff.approve", "attendance.manage", "files.approve", "leave.approve_hr"),
    ),
    "Admin overview": ("/admin/dashboard", ("staff.approve",)),
    "Alerts": ("/admin/alerts", ("staff.approve",)),
    "Employees": ("/admin/users", ("staff.approve",)),
    "Team": ("/admin/people", ("people.view", "people.manage")),
    "Team attendance": ("/admin/team-attendance", ("attendance.manage",)),
    "Laptop monitoring": ("/admin/monitoring", ("monitoring.view", "monitoring.approve")),
    "Leave types and balances": ("/admin/leave", ("leave.approve_hr", "leave.manage", "leave.adjust")),
    "Holidays": ("/admin/holidays", ("calendar.edit",)),
    "All order boards": ("/admin/order-boards", ("boards.manage",)),
    "Products": ("/admin/products", ("catalog.edit",)),
    "SEO & Partners": ("/admin/website", ("content.edit", "leads.view_all")),
    "Website builder": ("/admin/website-builder", ("website.layout",)),
    "Manage KOKO": ("/admin/koko", ("content.edit",)),
    "Reports": ("/admin/analytics", ("staff.approve", "insights.view")),
    "Complaints": ("/admin/complaints", ("staff.approve",)),
    "Activity log": ("/admin/audit", ("audit.view",)),
    "Settings": ("/admin/settings", ("staff.approve",)),
    "Roles": ("/admin/settings/roles", ("roles.manage",)),
    "Background jobs": ("/admin/settings/jobs", ("jobs.manage",)),
    "Protected permissions": ("/admin/settings/protected", ("roles.manage",)),
    "Ticket settings": ("/admin/ticket-settings", ("tickets.manage",)),
    "Manage KJS Bot": ("/admin/bot", ("bot.manage",)),
    "Announcements": ("/admin/announcements", ("announcements.send",)),
    "Office TV": ("/admin/screen", ("screen.manage",)),
}


class Linked(str):
    """An answer with a link under it."""

    link = ""


class OpenPage(BaseModel):
    page: str = Field(max_length=60)


def _open_for(u: User) -> list[str]:
    mine = effective_permissions(u)
    return [
        name
        for name, (link, needs) in PAGES.items()
        if (not needs or mine.intersection(needs))
        and visible(u, area_of_link(link))
        and (link != "/admin/leave" or running("leave"))
    ]


async def page_words(db: AsyncSession, u: User) -> dict[str, list[str]]:
    return {"page": _open_for(u)}


async def open_page(db: AsyncSession, u: User, now: datetime, page: str) -> str:
    if page not in _open_for(u):
        return "I can't find that page, or it isn't open for you. Look in the menu."
    out = Linked(f"That is on the {page} page.")
    out.link = PAGES[page][0]
    return out


OPEN_PAGE = Action(
    "Shows a link to the portal page for what no other function does, or when they ask where something is",
    open_page,
    takes=OpenPage,
    words=page_words,
)
