"""The Employees window on the attendance page (area `people`): what it shows (people.view) and the Manage tab's changes.
Rules: services/people_service.py. Changes need people.manage; remove and restore also staff.approve."""
import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.models.user import User
from app.services import people_service as svc

router = APIRouter()
log = logging.getLogger(__name__)


class PlaceIn(BaseModel):
    """Send what changes: department, manager_id, or both. manager_id null = top of the tree (admins only)."""
    department: str | None = Field(default=None, max_length=80)
    manager_id: int | None = None


class AccessIn(BaseModel):
    allowed: bool


def _also(permission: str):
    """A second permission on top of the route's own (remove and restore also need staff.approve)."""
    def check(user: User) -> User:
        if permission not in effective_permissions(user):
            raise AppError(403, "forbidden", "You don't have permission to do this.", {"needs": permission})
        return user
    return check


@router.patch("/{user_id}")
async def place(user_id: int, data: PlaceIn, user: User = Depends(require_permission("people.manage")),
                db: AsyncSession = Depends(get_db)):
    sent = data.model_fields_set
    if not sent:
        raise AppError(422, "nothing_to_change", "Send a department, a manager, or both.")
    return await svc.place(db, user, user_id,
                           dept=data.department if "department" in sent else svc.UNSET,
                           manager_id=data.manager_id if "manager_id" in sent else svc.UNSET)


@router.put("/{user_id}/access")
async def set_access(user_id: int, data: AccessIn, user: User = Depends(require_permission("people.manage")),
                     db: AsyncSession = Depends(get_db)):
    return await svc.set_access(db, user, user_id, data.allowed)


@router.post("/{user_id}/remove")
async def remove(user_id: int, user: User = Depends(require_permission("people.manage")),
                 db: AsyncSession = Depends(get_db)):
    return await svc.remove(db, _also("staff.approve")(user), user_id)


@router.post("/{user_id}/restore")
async def restore(user_id: int, user: User = Depends(require_permission("people.manage")),
                  db: AsyncSession = Depends(get_db)):
    return await svc.restore(db, _also("staff.approve")(user), user_id)


async def _viewer(user: User = Depends(current_user)) -> User:
    """people.view opens the window; people.manage does too (the Manage tab is inside it)."""
    if not svc.can_open(user):
        log.warning("auth.permission_denied", extra={"needs": svc.VIEW})  # as require_permission does
        raise AppError(403, "forbidden", "You don't have permission to do this.", {"needs": svc.VIEW})
    return user


@router.get("")
async def overview(user: User = Depends(_viewer), db: AsyncSession = Depends(get_db)):
    return await svc.overview(db, user)
