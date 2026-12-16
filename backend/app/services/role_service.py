"""Real roles (Part 3, uiRestructUpdate.md 7): a role is a named bundle of permissions; a person has one role plus their
own extra ticks. Only the super admin (the locked Super admin role, which alone has roles.manage) adds, edits and
deletes roles.

The safety rules (7.3), all checked here on the server:
1. Only the super admin creates, edits and deletes roles (the routes need roles.manage).
2. You only change people below you: their permissions all within yours, and fewer. The super admin changes anyone.
3. You can't give a permission you don't have.
4. Nobody changes their own role or permissions.
5. There is always at least one active super admin.
6. A role in use can't be deleted until you pick the role its people move to.
7. Every change is written to the activity log in the same transaction.

Each person keeps a copy of their role's permissions (users.role_permissions) and users.role ("admin" = the role gives
every permission but roles.manage, else "employee"); both are refreshed here, in the same transaction, whenever a
person's role or a role's permissions change."""

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.core.permissions import (
    ADMIN_BASE,
    EMPLOYEE_DEFAULTS,
    GIVE_PROTECTED,
    PERMISSIONS,
    effective_permissions,
    protected,
    unranked,
)
from app.models.role import Role
from app.models.user import User
from app.services import audit_service, protected_service

SUPER_ADMIN_EMAIL = "tech@kjsindia.com"  # the first super admin (decision 16)
SUPER = "Super admin"
MANAGE = "roles.manage"  # only the locked Super admin role has it
# Ticket settings and the office TV settings: never a personal extra tick. In a role they follow rule 3 like any
# key (you give one only if you have it), so approving or re-roling someone whose role has it works as for any other.
TICKETS_MANAGE, SCREEN_MANAGE = "tickets.manage", "screen.manage"


def starting_roles() -> list[tuple[str, list[str], bool, bool]]:
    """The 5 starting roles (7.2): name, permissions, is_locked, is_default. Migration 0044 has its own frozen copy;
    this one is for a new install and the tests (ensure_starting_roles)."""
    return [
        (SUPER, sorted(PERMISSIONS), True, False),
        ("Admin", sorted(ADMIN_BASE), False, False),
        (
            "HR",
            ["attendance.manage", "audit.view", "calendar.edit", "staff.approve", "tasks.assign"],
            False,
            False,
        ),
        (
            "Manager",
            [
                "assign.manage",
                "boards.manage",
                "leads.view",
                "leads.view_all",
                "monitoring.approve",
                "monitoring.view",
                "tasks.assign",
            ],
            False,
            False,
        ),
        ("Staff", ["leads.view"], False, True),
    ]


async def ensure_starting_roles(db: AsyncSession) -> None:
    """Adds any starting role that is missing (a new install; the tests empty the tables). Changes nothing else."""
    have = {n.lower() for n in (await db.scalars(select(Role.name))).all()}
    for name, perms, locked, default in starting_roles():
        if name.lower() not in have:
            db.add(Role(name=name, permissions=perms, is_locked=locked, is_default=default))
    await db.flush()
    await sync_locked_role(db)


# What an admin had when roles came (migration 0044), frozen: users.role says "admin" when a role gives all of these.
# A permission added to the code later doesn't change who is "admin" (else Admin people would turn "employee").
LEGACY_ADMIN_CORE = frozenset(
    {
        "leads.view",
        "leads.view_all",
        "catalog.edit",
        "staff.approve",
        "audit.view",
        "calendar.edit",
        "attendance.manage",
        "boards.manage",
        "assign.manage",
        "content.edit",
        "website.layout",
        "tasks.assign",
        "files.approve",
        "insights.view",
        "monitoring.view",
        "monitoring.approve",
    }
)


def legacy_role(perms) -> str:
    """users.role for a set of permissions: "admin" = full access (everything an admin had when roles came)."""
    return "admin" if LEGACY_ADMIN_CORE <= set(perms) else "employee"


def role_permissions(role: Role) -> list[str]:
    """What a role gives. The locked Super admin role means "everything": every permission in the code today, a new
    one included, whatever its stored list says."""
    return sorted(PERMISSIONS) if role.is_locked else sorted(p for p in role.permissions if p in PERMISSIONS)


def apply_role(user: User, role: Role) -> None:
    """Gives `user` this role: its id, a copy of its permissions, and users.role in step."""
    user.role_id = role.id
    user.role_permissions = role_permissions(role)
    user.role = legacy_role(user.role_permissions)


async def sync_locked_role(db: AsyncSession) -> None:
    """The Super admin role and its people get every permission in the code (one added since included). Called at a
    super admin's login and with the starting roles; does nothing when nothing changed."""
    role = await db.scalar(select(Role).where(Role.is_locked))
    if role is None or sorted(role.permissions) == sorted(PERMISSIONS):
        return
    role.permissions = sorted(PERMISSIONS)
    await db.flush()
    await _refresh_people(db, role)


async def by_name(db: AsyncSession, name: str) -> Role | None:
    return await db.scalar(select(Role).where(func.lower(Role.name) == name.lower()))


async def default_role(db: AsyncSession) -> Role | None:
    return await db.scalar(select(Role).where(Role.is_default))


async def new_account_role(db: AsyncSession, email: str, admin: bool = False) -> Role | None:
    """Which role a new account gets (see give_new_account_role), without touching it: create_user asks this
    BEFORE making the Firebase login, so a refused role leaves no login behind."""
    if email.lower() == SUPER_ADMIN_EMAIL and admin:
        return await by_name(db, SUPER)
    if admin:
        role = await by_name(db, "Admin")
        if role is None and await db.scalar(select(func.count()).select_from(Role)):
            raise AppError(
                409,
                "no_admin_role",
                "There's no role named Admin any more: give this person a role in Settings > Roles instead.",
            )
        return role
    return await default_role(db)


async def give_new_account_role(db: AsyncSession, user: User, admin: bool = False) -> None:
    """The role of a new account, when roles exist (a new install before migration 0044 has none: the old rule).
    The super admin email gets Super admin; an account made as an admin gets Admin; anyone else the default role.
    The staff form's "admin" choice needs a role named Admin: if the super admin renamed or deleted it, the choice is
    refused (pick the role instead), never half-applied (users.role "admin" without a full-access role)."""
    role = await new_account_role(db, user.email, admin)
    if role is not None:
        apply_role(user, role)


async def at_login(db: AsyncSession, user: User) -> None:
    """At each login: a super admin's role picks up permissions added to the code since; and when NOBODY is an
    active super admin (a new install whose first admin isn't tech@, or tech@ made as Staff), the active
    tech@kjsindia.com becomes one, so roles can always be managed (decision 16)."""
    if MANAGE in (user.role_permissions or []):
        await sync_locked_role(db)
        return
    if user.email.lower() != SUPER_ADMIN_EMAIL or user.status != "active":
        return
    await _lock_roles(db)
    role = await by_name(db, SUPER)
    if role is None or await active_super_admins(db):
        return
    # First setup only: if anyone holds the role (a super admin switched off, say), nobody is promoted quietly
    if await db.scalar(select(func.count()).select_from(User).where(User.role_id == role.id)):
        return
    before = {"role_id": user.role_id}
    apply_role(user, role)
    audit_service.record(
        db,
        actor=None,
        action="user.role_changed",
        entity_type="user",
        entity_id=user.id,
        before=before,
        after={"role_id": role.id, "role_name": role.name, "why": "first super admin"},
    )


def is_super_admin(user: User) -> bool:
    return MANAGE in effective_permissions(user)


# ---------- The rules about people (2, 3, 4) ----------

# What every account starts with (leads.view): not counted when comparing access. HR has no leads.view, yet Staff
# (who have only that) are below HR, and HR may give the Staff role.
BASELINE = frozenset(EMPLOYEE_DEFAULTS)


def check_can_change(actor: User, target: User) -> None:
    """Rules 4 and 2: not yourself; and only someone below you (all their permissions within yours, and fewer; the
    baseline leads.view not counted). The super admin may change anyone but themselves."""
    if target.id == actor.id:
        raise AppError(422, "self_change", "You can't change your own account.")
    if is_super_admin(actor):
        return
    held = sorted(
        k for k in (effective_permissions(target) - BASELINE) & protected() if not can_give_key(actor, k)
    )
    if held:
        # Else a save of their other ticks (or a new role) could quietly take a protected permission away
        raise AppError(
            403,
            "protected_holder",
            "This person has a protected permission you can't give: only the super admin or a trusted admin who "
            "has it can change their access.",
        )  # which one is not said: the list is the super admin's only
    # Below you = all their access within yours, and less of it. A protected permission never makes you senior
    p = unranked()
    mine, theirs = effective_permissions(actor) - BASELINE, effective_permissions(target) - BASELINE
    if not (theirs <= mine and theirs - p < mine - p):
        raise AppError(
            403,
            "not_below_you",
            "You can only change people whose access is less than yours (not an equal or higher role).",
        )


GIVE_EQUAL = "roles.give_equal"  # decision 18: may give a role equal to your own


def can_give_key(actor: User, key: str) -> bool:
    """Plan F: may this person give or remove this permission? Not protected: rule 3 (have it yourself). Protected:
    the super admin, or a trusted admin (permissions.give_protected) who has it too. permissions.give_protected and
    roles.manage: the super admin only."""
    if is_super_admin(actor):
        return True
    mine = effective_permissions(actor)
    if key not in protected():
        return key in mine
    return GIVE_PROTECTED in mine and key in mine and key not in (GIVE_PROTECTED, MANAGE)


def check_can_give(actor: User, permissions, extras: bool = False, role: bool = False, before=None) -> None:
    """Rule 3: nobody gives a permission they don't have (the baseline leads.view not counted). roles.manage only
    comes with the Super admin role: never as a personal extra (`extras`), whoever gives it.
    `role`: these are a role's permissions. Without roles.give_equal (decision 18, ticked at approval) the role must
    be below yours, not equal; the super admin gives any role.
    `before`: the extras the person has now (set_permissions, approve): a protected one being REMOVED is checked too.
    Protected ones (plan F): only the super admin or a trusted admin who has it gives or removes them."""
    asked = set(permissions) - BASELINE
    if MANAGE in asked and (extras or not is_super_admin(actor)):
        raise AppError(403, "forbidden", "Managing roles comes only with the Super admin role.")
    for key, what in ((TICKETS_MANAGE, "Ticket settings"), (SCREEN_MANAGE, "Office TV screen settings")):
        if key in asked and extras:
            raise AppError(403, "forbidden", f"{what} come only with a role, never as a personal extra.")
    old = set(before or []) - BASELINE
    changed = (asked - old) | (old - asked) if before is not None else asked
    refused = sorted(k for k in changed & protected() if not can_give_key(actor, k))
    if refused:
        raise AppError(
            403,
            "protected",
            "Only the super admin, or a trusted admin who has it, gives or removes a protected permission.",
        )  # which one is not said: the list is the super admin's only
    mine = effective_permissions(actor)
    p = unranked()
    rank_mine, rank_asked = mine - BASELINE - p, asked - p  # a protected permission doesn't make you senior
    if (
        role
        and not is_super_admin(actor)
        and GIVE_EQUAL not in mine
        and asked <= mine
        and rank_asked == rank_mine
    ):
        raise AppError(
            403,
            "equal_role",
            "You may give only roles below your own: giving your own role needs the "
            '"May give a role equal to their own" permission.',
        )
    missing = (
        sorted(asked - mine) if not is_super_admin(actor) else []
    )  # their copy may lack keys added since login
    if missing:
        raise AppError(403, "forbidden", "You can't give permissions you don't have.", {"not_yours": missing})


async def active_super_admins(db: AsyncSession) -> int:
    """Rule 5: how many active people have the Super admin role (roles.manage comes only from it)."""
    return (
        await db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.status == "active", User.role_permissions.contains([MANAGE]))
        )
        or 0
    )


async def check_not_last_super_admin(db: AsyncSession, target: User) -> None:
    """Rule 5: the last active super admin can't lose the role or be switched off. Under the roles lock: two super
    admins demoting each other at the same moment are done one after the other, so the second sees the first."""
    if MANAGE not in (target.role_permissions or []) or target.status != "active":
        return
    await _lock_roles(db)
    if await active_super_admins(db) <= 1:
        raise AppError(
            409, "last_super_admin", "This is the only super admin: make someone else super admin first."
        )


# ---------- Roles (rules 1, 6, 7) ----------


def _clean_permissions(perms, locked: bool) -> list[str]:
    unknown = sorted(p for p in perms if p not in PERMISSIONS)
    if unknown:
        raise AppError(422, "unknown_permission", "Unknown permission.", {"unknown": unknown})
    if MANAGE in perms and not locked:
        raise AppError(422, "super_only", "Managing roles belongs to the Super admin role only.")
    return sorted(set(perms))


def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not 2 <= len(name) <= cfg().roles.name_max:
        raise AppError(422, "bad_name", f"A role name needs 2 to {cfg().roles.name_max} characters.")
    return name


async def _name_taken(db: AsyncSession, name: str, other_than: int | None = None) -> bool:
    q = select(func.count()).select_from(Role).where(func.lower(Role.name) == name.lower())
    if other_than is not None:
        q = q.where(Role.id != other_than)
    return bool(await db.scalar(q))


def role_out(role: Role, people: int) -> dict:
    return {
        "id": role.id,
        "name": role.name,
        "permissions": sorted(role.permissions),
        "is_locked": role.is_locked,
        "is_default": role.is_default,
        "version": role.version,
        "people": people,
    }


async def list_roles(db: AsyncSession, actor: User | None = None) -> list[dict]:
    """With `actor`: can_give per role (the server's own rules), so the role picker never offers one it refuses."""
    if actor is not None:
        await protected_service.load(db)
    counts = dict(
        (
            await db.execute(
                select(User.role_id, func.count()).where(User.role_id.is_not(None)).group_by(User.role_id)
            )
        ).all()
    )
    rows = (await db.scalars(select(Role).order_by(Role.is_locked.desc(), Role.id))).all()
    out = [role_out(r, counts.get(r.id, 0)) for r in rows]
    if actor is not None:
        for r, o in zip(rows, out):
            try:
                if r.is_locked and not is_super_admin(actor):  # the super admin makes another super admin
                    raise AppError(403, "locked", "")
                check_can_give(actor, role_permissions(r), role=True)
                o["can_give"] = True
            except AppError:
                o["can_give"] = False
    return out


async def lock(db: AsyncSession) -> None:
    """Take the roles lock FIRST, before locking any user row: a role save locks the lock, then its people's rows; a
    change to a person must take them in the same order, or the two could wait for each other (a deadlock).
    Then the protected list as saved now (plan F): a change to the list takes this lock too, so it can't slip in."""
    await _lock_roles(db)
    await protected_service.load(db)


async def _lock_roles(db: AsyncSession) -> None:
    # One role change at a time (the limit, the default role, a name): two saves at once can't both pass the checks
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext('roles'))"))


async def _refresh_people(db: AsyncSession, role: Role) -> None:
    """Rule 7's other half: everyone with this role gets its new permissions in the same transaction."""
    perms = role_permissions(role)
    await db.execute(
        update(User).where(User.role_id == role.id).values(role_permissions=perms, role=legacy_role(perms))
    )


async def create_role(db: AsyncSession, actor: User, name: str, permissions: list[str]) -> dict:
    await _lock_roles(db)
    name = _clean_name(name)
    perms = _clean_permissions(permissions, locked=False)
    if await db.scalar(select(func.count()).select_from(Role)) >= cfg().roles.roles_max:
        raise AppError(409, "too_many_roles", f"At most {cfg().roles.roles_max} roles (roles.ini).")
    if await _name_taken(db, name):
        raise AppError(409, "duplicate", "A role with this name already exists.")
    role = Role(name=name, permissions=perms, created_by=actor.id, updated_by=actor.id)
    db.add(role)
    await db.flush()
    audit_service.record(
        db,
        actor=actor,
        action="role.created",
        entity_type="role",
        entity_id=role.id,
        after={"name": name, "permissions": perms},
    )
    await db.commit()
    return role_out(role, 0)


async def update_role(db: AsyncSession, actor: User, role_id: int, version: int, changes: dict) -> dict:
    """Rename, change the permissions, or make it the default. `version` is what the editor loaded: a role saved by
    someone else since is refused (409 stale), never silently overwritten."""
    await _lock_roles(db)
    role = await get_or_404(
        db, Role, role_id, "Role not found.", with_for_update=True, populate_existing=True
    )
    if role.is_locked:
        raise AppError(422, "locked", "The Super admin role can't be changed.")
    if role.version != version:
        raise AppError(
            409, "stale", "Someone else saved this role meanwhile. Reload it, then make your change again."
        )
    before = {"name": role.name, "permissions": sorted(role.permissions), "is_default": role.is_default}
    if "name" in changes:
        name = _clean_name(changes["name"])
        if await _name_taken(db, name, other_than=role.id):
            raise AppError(409, "duplicate", "A role with this name already exists.")
        role.name = name
    if "permissions" in changes:
        new = _clean_permissions(changes["permissions"], locked=False)
        if legacy_role(role.permissions) == "admin" and legacy_role(new) != "admin":
            dropped = sorted(LEGACY_ADMIN_CORE - set(new))
            raise AppError(
                422,
                "would_drop_admins",
                "This role gives full admin access: taking these away would take admin powers from all its "
                "people. Make a new role with less access and move people to it instead.",
                {"dropped": dropped},
            )
        role.permissions = new
    if changes.get("is_default") is True and not role.is_default:
        await db.execute(update(Role).where(Role.is_default).values(is_default=False))
        await db.flush()
        role.is_default = True
    elif changes.get("is_default") is False and role.is_default:
        raise AppError(
            422, "need_default", "One role must be the default: make another role the default instead."
        )
    after = {"name": role.name, "permissions": sorted(role.permissions), "is_default": role.is_default}
    if after != before:
        role.version += 1
        role.updated_by = actor.id
        await db.flush()
        await _refresh_people(db, role)
        audit_service.record(
            db,
            actor=actor,
            action="role.updated",
            entity_type="role",
            entity_id=role.id,
            before=before,
            after=after,
        )
    await db.commit()
    people = await db.scalar(select(func.count()).select_from(User).where(User.role_id == role.id)) or 0
    return role_out(role, people)


async def delete_role(db: AsyncSession, actor: User, role_id: int, move_to: int | None) -> None:
    """Rule 6: a role in use is deleted only with `move_to`, the role its people get instead (in the same
    transaction). The Super admin role and the default role can't be deleted."""
    await _lock_roles(db)
    role = await get_or_404(db, Role, role_id, "Role not found.", with_for_update=True)
    if role.is_locked:
        raise AppError(422, "locked", "The Super admin role can't be deleted.")
    if role.is_default:
        raise AppError(
            422,
            "need_default",
            "This is the default role for new people: make another role the default first.",
        )
    people = list((await db.scalars(select(User).where(User.role_id == role.id).with_for_update())).all())
    moved_to = None
    if people:
        if move_to is None:
            raise AppError(
                409, "in_use", "People have this role: pick the role they move to.", {"people": len(people)}
            )
        moved_to = await db.get(Role, move_to)
        if moved_to is None or moved_to.id == role.id:
            raise AppError(422, "bad_move_to", "Pick another existing role for its people.")
        if moved_to.is_locked:
            raise AppError(422, "bad_move_to", "People can't be moved to the Super admin role this way.")
        for u in people:
            apply_role(u, moved_to)
            u.permissions = []  # extras given against the deleted role don't come along
        await db.flush()
    audit_service.record(
        db,
        actor=actor,
        action="role.deleted",
        entity_type="role",
        entity_id=role.id,
        before={"name": role.name, "permissions": sorted(role.permissions)},
        after={"moved_to": moved_to.name if moved_to else None, "people": len(people)},
    )
    await db.delete(role)
    await db.commit()


# ---------- A person's role ----------


async def assign_role(db: AsyncSession, actor: User, user_id: int, role_id: int) -> User:
    """Rules 2-5 and 7: give someone a role."""
    await lock(db)  # the roles lock, then the protected list as saved now (plan F)
    await _lock_roles(db)  # before the person's row (see lock())
    target = await get_or_404(
        db, User, user_id, "User not found.", with_for_update=True, populate_existing=True
    )
    role = await get_or_404(db, Role, role_id, "Role not found.")
    check_can_change(actor, target)
    if target.status != "pending" and actor.role != "admin":
        # Changing an existing account is an admin's job on every route (auth_service: "Only an admin can change an
        # existing account"); someone who only approves sign-ups (HR) doesn't change active people's roles
        raise AppError(403, "admins_only", "Only an admin can change an existing account's role.")
    check_can_give(actor, role_permissions(role), role=True)
    if target.role_id == role.id:
        return target
    # Their extras go with the old role: a protected one among them is a removal (plan F)
    check_can_give(actor, [], extras=True, before=target.permissions)
    if MANAGE not in role.permissions:
        await check_not_last_super_admin(db, target)
    before = {"role_id": target.role_id, "role": target.role, "extras": sorted(target.permissions or [])}
    apply_role(target, role)
    target.permissions = []  # their extras were given against the old role: the new role decides (a demotion sticks)
    audit_service.record(
        db,
        actor=actor,
        action="user.role_changed",
        entity_type="user",
        entity_id=target.id,
        before=before,
        after={"role_id": role.id, "role_name": role.name, "extras": []},
    )
    await db.commit()
    return target
