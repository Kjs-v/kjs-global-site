"""The Employees window on the attendance page: the hierarchy (who reports to whom, in which department).

Step 2: the Manage tab's changes. Everyone here is a User; there is no table of its own:
- department = users.branch, one of people.ini `departments` (its spelling)
- manager    = users.reporting_to
- may open the window = people.view (from their role, or their own extra tick)

Placed (in the trees): active, and either under a manager with a listed department, or an admin with no manager
(the top of the tree). Anyone else active waits under "Waiting to be placed": a new joiner, someone whose
department was taken off the list, or someone whose manager was removed while they were away.

Who may change what (every change is audited, in the same transaction):
- people.manage: place and move people, tick "Can open Employees" (people.view only, never people.manage).
- Remove and restore also need staff.approve: removing switches the account off (auth_service.set_status: logged
  out, leads and batch handed back), as Manage employees does, so it is no new power. Restore: admins only (as there).
- Never yourself, and only people below you (auth_service.check_can_manage: the roles rules).
"""
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.models.user import User
from app.services import audit_service, auth_service, role_service

VIEW, MANAGE = "people.view", "people.manage"
UNSET = object()  # "not sent" (a manager of None means "no manager")


def department(name: str | None) -> str | None:
    """The listed spelling of a department ("  sales " -> "Sales"), or None when it is not on the list."""
    key = " ".join((name or "").split()).lower()
    return next((d for d in cfg().people.departments if d.lower() == key), None) if key else None


def is_top(u: User) -> bool:
    """An admin with no manager: the top of the tree (needs no department)."""
    return u.reporting_to is None and u.role == "admin"


def is_placed(u: User) -> bool:
    return u.status == "active" and (is_top(u) or (u.reporting_to is not None and department(u.branch) is not None))


def can_open(u: User) -> bool:
    return VIEW in effective_permissions(u)


def person_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "job_title": u.job_title, "status": u.status,
            "department": department(u.branch), "manager_id": u.reporting_to,
            "placed": is_placed(u), "top": is_top(u), "can_open": can_open(u)}


async def _target(db: AsyncSession, actor: User, user_id: int, status: str = "active") -> User:
    """The person to change, row locked (roles lock first, as everywhere), after the who-may-change-whom rules."""
    await role_service.lock(db)
    u = await db.get(User, user_id, with_for_update=True, populate_existing=True)
    if u is None or u.status not in ("active", "disabled"):  # sign-ups are decided in Approvals
        raise AppError(404, "not_found", "Employee not found.")
    auth_service.check_can_manage(actor, u)
    if u.status != status:
        raise AppError(409, "wrong_status", "This person is removed: restore them first." if status == "active"
                       else "This person is not removed.")
    return u


async def place(db: AsyncSession, actor: User, user_id: int, dept=UNSET, manager_id=UNSET) -> dict:
    """Place or move someone: their department, their manager, or both (what isn't sent stays)."""
    u = await _target(db, actor, user_id)
    before = {"department": u.branch, "manager_id": u.reporting_to}
    if dept is not UNSET:
        name = department(dept)
        if name is None:
            raise AppError(422, "unknown_department", "Pick a department from the list.",
                           {"departments": cfg().people.departments})
        u.branch = name
    if manager_id is not UNSET:
        if manager_id is None:
            if u.role != "admin":  # the top of the tree is an admin; everyone else reports to someone
                raise AppError(422, "needs_manager", "Pick who this person reports to.")
        else:
            boss = await auth_service.check_manager(db, u.id, manager_id)
            if not is_placed(boss):
                raise AppError(422, "manager_not_placed", f"Place {boss.name} in the hierarchy first.")
        u.reporting_to = manager_id
    after = {"department": u.branch, "manager_id": u.reporting_to}
    if after != before:
        audit_service.record(db, actor=actor, action="people.placed", entity_type="user", entity_id=u.id,
                             before=before, after=after)
        await db.commit()
    return person_out(u)


async def set_access(db: AsyncSession, actor: User, user_id: int, allowed: bool) -> dict:
    """The "Can open Employees" tick: people.view as the person's own extra. Their role may give it already."""
    u = await _target(db, actor, user_id)
    role_gives = VIEW in effective_permissions(u) and VIEW not in (u.permissions or [])
    if role_gives and not allowed:
        raise AppError(409, "from_role", "Their role lets them open Employees: change their role to take it away.")
    role_service.check_can_give(actor, [VIEW], extras=True)  # you can't give what you don't have
    before = sorted(u.permissions or [])
    after = sorted((set(before) | {VIEW}) if allowed else (set(before) - {VIEW}))
    if after != before:
        u.permissions = after
        audit_service.record(db, actor=actor, action="user.permissions_changed", entity_type="user",
                             entity_id=u.id, before={"permissions": before}, after={"permissions": after})
        await db.commit()
    return person_out(u)


async def remove(db: AsyncSession, actor: User, user_id: int) -> dict:
    """Remove someone: the people under them move up to their manager, then their account is switched off
    (auth_service.set_status: logged out, open leads and batch handed back). One transaction: all or nothing."""
    u = await _target(db, actor, user_id)
    moved = list(await db.scalars(select(User.id).where(User.reporting_to == u.id, User.status == "active")
                                  .order_by(User.id)))
    if moved:
        await db.execute(update(User).where(User.id.in_(moved)).values(reporting_to=u.reporting_to))
        audit_service.record(db, actor=actor, action="people.reports_moved", entity_type="user", entity_id=u.id,
                             after={"moved": moved, "new_manager_id": u.reporting_to})
    await auth_service.set_status(db, actor, u.id, "disabled")  # its own checks and audit row; commits all
    return person_out(u) | {"moved": moved}


async def restore(db: AsyncSession, actor: User, user_id: int) -> dict:
    """Bring a removed person back (their account on again). The people who moved up stay where they are; if
    their own manager is no longer active, they wait to be placed."""
    u = await _target(db, actor, user_id, status="disabled")
    if u.reporting_to is not None:
        boss = await db.get(User, u.reporting_to)
        if boss is None or boss.status != "active":
            audit_service.record(db, actor=actor, action="people.manager_cleared", entity_type="user",
                                 entity_id=u.id, before={"manager_id": u.reporting_to}, after={"manager_id": None})
            u.reporting_to = None
            await db.flush()  # before set_status reloads the row (populate_existing)
    await auth_service.set_status(db, actor, u.id, "active")  # admins only; its own audit row; commits all
    return person_out(u)
