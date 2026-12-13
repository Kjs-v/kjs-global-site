"""Roles (Part 3; Settings > Roles and the role picker in Manage employees; the `roles` module).

- See the roles, give someone a role (PUT /admin/roles/people/{user_id}): `staff.approve` (who manages people). The rules in role_service still apply:
  only people below you, only roles within your own access, never yourself, never the last super admin.
- Add, edit and delete roles: `roles.manage` (the super admin only)."""

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission
from app.core.errors import AppError
from app.models.user import User
from app.schemas.auth import UserOut
from app.services import role_service

router = APIRouter()
people = require_permission("staff.approve")
manager = require_permission("roles.manage")


class RoleIn(BaseModel):
    name: str = Field(max_length=200)  # trimmed and checked by the service (roles.ini name_max)
    permissions: list[str] = Field(default_factory=list, max_length=100)


class RolePatchIn(BaseModel):
    version: int = Field(ge=1)  # the version the editor loaded (two saves at once: the second is refused)
    name: str | None = Field(None, max_length=200)
    permissions: list[str] | None = Field(None, max_length=100)
    is_default: bool | None = None


class AssignIn(BaseModel):
    role_id: int = Field(ge=1)


@router.get("/roles")
async def roles(user: User = Depends(people), db: AsyncSession = Depends(get_db)):
    return await role_service.list_roles(db, user)  # can_give per role for the picker


@router.post("/roles", status_code=201)
async def create(data: RoleIn, user: User = Depends(manager), db: AsyncSession = Depends(get_db)):
    return await role_service.create_role(db, user, data.name, data.permissions)


@router.patch("/roles/{role_id}")
async def edit(
    data: RolePatchIn,
    role_id: int = Path(ge=1),
    user: User = Depends(manager),
    db: AsyncSession = Depends(get_db),
):
    changes = data.model_dump(exclude_unset=True, exclude={"version"})
    if any(v is None for v in changes.values()):
        raise AppError(422, "empty", "Send a value for each field you change.")
    return await role_service.update_role(db, user, role_id, data.version, changes)


@router.delete("/roles/{role_id}", status_code=204)
async def remove(
    role_id: int = Path(ge=1),
    move_to: int | None = Query(None, ge=1),
    user: User = Depends(manager),
    db: AsyncSession = Depends(get_db),
):
    await role_service.delete_role(db, user, role_id, move_to)


@router.put(
    "/roles/people/{user_id}"
)  # not under /admin/users: that path is always on, this is the roles area
async def assign(
    data: AssignIn,
    user_id: int = Path(ge=1),
    user: User = Depends(people),
    db: AsyncSession = Depends(get_db),
):
    return UserOut.model_validate(await role_service.assign_role(db, user, user_id, data.role_id))
