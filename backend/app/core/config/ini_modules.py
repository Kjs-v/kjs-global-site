"""The shape of config/modules.ini: the portal areas switched on in phases (used by app/core/modules.py).

Kept apart from ini_models.py (on the file-size allow-list, it may not grow); Config there uses this class.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

MODULE_LEVELS = {"off": 0, "admin": 1, "on": 2}  # on = everyone, admin = admins only, off = nobody
ModuleLevel = Literal["on", "admin", "off"]
# area -> areas it needs, switched on at least as far (batches go only to staff who checked in)
# monitoring: the laptop agent runs only while someone is checked in, so it needs attendance
MODULE_NEEDS = {
    "batches": ("attendance",),
    "site_insights": ("analytics",),
    "monitoring": ("attendance",),  # insights: a tab on Reports
    "breaks": ("attendance",),
    "meetings": ("attendance",),
    "people": ("attendance",),
    "leave": ("attendance",),
}  # people: in the attendance page's bar


class ModulesIni(BaseModel):
    """Portal areas released in phases. Leads, tasks, My day, profile, approvals, users and settings
    have no switch: they are always on."""

    model_config = ConfigDict(extra="forbid")  # a misspelt area is refused, never silently ignored

    batches: ModuleLevel = "on"  # My batches, Auto-assign
    order_boards: ModuleLevel = "on"  # order boards (employee + admin), their files and alerts
    attendance: ModuleLevel = "on"  # attendance, team attendance, holidays, leave, shifts, availability
    website_admin: ModuleLevel = "on"  # All Products, SEO & Partners, Manage KOKO
    analytics: ModuleLevel = "on"
    alerts: ModuleLevel = "on"
    audit: ModuleLevel = "on"
    chat: ModuleLevel = "on"  # Chat: channels, groups, direct messages (API and live connection)
    # Website insights tab on Reports; off = visitors are not recorded. Off when the line is missing, so a
    # modules.ini with analytics = off and no site_insights line stays valid (it needs analytics).
    site_insights: ModuleLevel = "off"
    # Laptop monitoring: the attendance feed for its server (and, later, its pages). Off when the line is missing.
    monitoring: ModuleLevel = "off"
    breaks: ModuleLevel = "off"  # starting a break (ending one always works). Off when the line is missing.
    # starting a meeting and the Meetings page (ending one and writing its MoM always work). Off when missing.
    meetings: ModuleLevel = "off"
    # Admin > Website builder (page sections, client packs). Off when the line is missing. The public site still
    # reads its layout when off: it then gets the default order.
    website_builder: ModuleLevel = "off"
    roles: ModuleLevel = "on"  # Settings > Roles; on by default: people's access depends on roles
    people: ModuleLevel = "off"  # the Employees window on the attendance page. Off when the line is missing.
    tickets: ModuleLevel = "off"  # Tasks & Track (tickets) and Ticket settings. Off when the line is missing.
    bot: ModuleLevel = "off"  # KJS Bot: a chat of your own with your notifications; nothing while chat is hidden. Off if missing.
    # KJS Bot understands plain sentences (AI, services/bot_ai.py). Off: its /commands work as before. Needs STAFF_BOT_KEY.
    bot_ai: ModuleLevel = "off"
    screen: ModuleLevel = "off"  # the office TV (/screen) and Manage dashboard. Off when the line is missing.
    # Leave balances (types, policies, ledger). Off: asking for and approving leave work as before, no balances shown
    leave: ModuleLevel = "off"
    # Buyer records from the KJS lead platform (R146): its endpoint and the records page's source filter.
    # Off when the line is missing.
    lead_agent: ModuleLevel = "off"
    # Lead harvesting: the whole lead platform (leads, search tasks, block list, reports, agent) inside the portal.
    # Off when the line is missing.
    lead_harvest: ModuleLevel = "off"
    # Announcements to all staff (sending needs announcements.send). Off when the line is missing.
    announcements: ModuleLevel = "off"

    @field_validator("*", mode="before")
    @classmethod
    def lower(cls, v):
        return v.strip().lower() if isinstance(v, str) else v  # "On" and " on" are fine

    @model_validator(mode="after")
    def needs(self):
        for area, needed in MODULE_NEEDS.items():
            for other in needed:
                mine, theirs = getattr(self, area), getattr(self, other)
                if MODULE_LEVELS[mine] > MODULE_LEVELS[theirs]:
                    raise ValueError(
                        f"{area} = {mine} needs {other} switched on at least as far, but {other} = {theirs}"
                    )
        return self
