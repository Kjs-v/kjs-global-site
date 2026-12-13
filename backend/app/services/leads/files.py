"""Files on a lead: the access rule, registered with file_service at import."""

from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.models.lead import Lead
from app.models.user import User
from app.services import file_service
from app.services.leads._common import _can_see_all, _lead_for


def _lead_id(owner_id: str) -> int | None:
    """'7' and '007' -> 7. Anything else ('abc', '²', a number too big for the database) -> None."""
    if not (owner_id.isascii() and owner_id.isdigit()) or len(owner_id) > 10:
        return None
    n = int(owner_id)
    return n if 0 < n <= 2**31 - 1 else None  # leads.id is a database "integer"


def _clean_lead_id(owner_id: str) -> str:
    n = _lead_id(owner_id)
    return str(n) if n else owner_id  # a bad id stays as it is, and the access check then refuses it


async def _files_access(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    """Files on a lead (a visiting card, a price list): whoever can see the lead can see its files.
    Adding or asking to delete needs the lead to be yours (or leads.view_all), not just unassigned."""
    lead_id = _lead_id(owner_id)
    if "leads.view" not in effective_permissions(user) or lead_id is None:
        return False
    try:
        lead = await _lead_for(db, user, lead_id)
    except AppError:
        # Typed in by this user, then sent to the buyer's colleague (one buyer, one person): they may still add
        # the visiting card they picked in the same form, and see it
        lead = await db.get(Lead, lead_id)
        window = timedelta(minutes=cfg().leads.creator_file_minutes)
        return (
            lead is not None
            and lead.created_by == user.id
            and action == "add"
            and datetime.now(timezone.utc) - lead.created_at <= window
        )
    return action == "read" or lead.assigned_to == user.id or _can_see_all(user)


file_service.register_owner("lead", _files_access, clean=_clean_lead_id)
