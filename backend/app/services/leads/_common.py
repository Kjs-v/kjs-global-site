"""Helpers shared by the lead modules: the logger, who may see which lead, the buyer match keys."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.models.lead import Lead
from app.models.user import User
from app.services import lead_person_service

log = logging.getLogger("app.services.lead_service")  # the name it had before the split


def _can_see_all(user: User) -> bool:
    return "leads.view_all" in effective_permissions(user)


def _match_keys(lead: Lead) -> list[str]:
    """What ties a lead to a person: its full phone number (every digit, country code included, so
    "+91 98765 43210" and "+1 98765 43210" stay two people) and its email."""
    return lead_person_service.keys_of(lead.phone, lead.email)


def _visible(q, user: User):
    """Leads this person may see: all (leads.view_all), else their own + unassigned ones."""
    if _can_see_all(user):
        return q
    return q.where((Lead.assigned_to == user.id) | (Lead.assigned_to.is_(None)))


async def _lead_for(db: AsyncSession, user: User, lead_id: int, lock: bool = False) -> Lead:
    # lock=True for changes: if two people take the same unassigned lead at once, the second waits,
    # then sees it is no longer unassigned and gets "not found" instead of silently overwriting.
    lead = await db.get(Lead, lead_id, with_for_update=lock, populate_existing=lock)
    if lead is None or not (_can_see_all(user) or lead.assigned_to in (None, user.id)):
        raise AppError(404, "not_found", "Lead not found.")
    return lead
