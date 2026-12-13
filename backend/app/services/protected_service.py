"""Protected permissions (plan F, Settings > Protected permissions). Only the super admin (roles.manage) sees and
edits the list; nobody else is told what is on it (the staff screen only learns "you can / can't give this").

- On the list: only the super admin, or a trusted admin (permissions.give_protected) who has it too, gives or
  removes it; having one never makes you senior (role_service). Adding a key takes it from nobody.
- permissions.give_protected and roles.manage are always on it (can't be taken off). Unknown keys are refused.
- Every change goes in the audit log. Read at start and every few seconds (config_override_service.refresh_loop),
  and right after a change."""

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.core.permissions import ALWAYS_PROTECTED, EMPLOYEE_DEFAULTS, PERMISSIONS, protected, set_protected
from app.models.protected_permission import ProtectedPermission
from app.models.user import User
from app.services import audit_service

_started = 0  # reads started
_applied = (
    0  # the newest read whose answer is in use: an older read finishing later never puts an old list back
)


async def load(db: AsyncSession | None = None) -> None:
    global _started, _applied
    _started += 1
    mine = _started

    async def _read(s: AsyncSession) -> list[str]:
        return list((await s.scalars(select(ProtectedPermission.key))).all())

    if db is not None:
        keys = await _read(db)
    else:
        async with AsyncSessionLocal() as s:
            keys = await _read(s)
    if mine > _applied:
        _applied = mine
        set_protected(keys)


def listing() -> list[dict]:
    on = protected()
    return [
        {"key": k, "label": v, "protected": k in on, "fixed": k in ALWAYS_PROTECTED}
        for k, v in PERMISSIONS.items()
    ]


async def set_key(db: AsyncSession, actor: User, key: str, on: bool) -> list[dict]:
    if key not in PERMISSIONS:
        raise AppError(422, "unknown_permission", "Unknown permission.", {"unknown": [key]})
    if key in ALWAYS_PROTECTED:
        raise AppError(422, "always_protected", "This one is always protected.")
    if key in EMPLOYEE_DEFAULTS:
        raise AppError(422, "baseline", "Everyone has this one: it can't be protected.")
    from app.services import role_service  # here: role_service imports this module

    await role_service.lock(db)  # the same lock as every change to a person: none runs on the old list
    was = key in protected()
    if on:
        await db.execute(
            insert(ProtectedPermission)
            .values(key=key, added_by=actor.id)
            .on_conflict_do_nothing(index_elements=["key"])
        )
    else:
        await db.execute(delete(ProtectedPermission).where(ProtectedPermission.key == key))
    if was != on:
        audit_service.record(
            db,
            actor=actor,
            action="permissions.protected_changed",
            entity_type="permission",
            entity_id=key,
            before={"protected": was},
            after={"protected": on},
        )
    await db.commit()
    await load(db)
    return listing()
