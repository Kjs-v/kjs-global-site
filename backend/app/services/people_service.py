"""The Employees window on the attendance page: the hierarchy (who reports to whom, in which department).

Step 2: the Manage tab's changes. Everyone here is a User; there is no table of its own:
- department = users.branch, one of people.ini `departments` (its spelling)
- manager    = users.reporting_to
- may open the window = people.view (from their role, or their own extra tick)

Placed (in the trees): the tops (admins with no manager), then everyone active who reaches a top through placed
managers, with a listed department (placed_ids: one rule for the window and every change). Anyone else active waits
under "Waiting to be placed": a new joiner, someone whose department was taken off the list, or anyone under a
manager who was switched off (in Manage employees) or who waits themselves.

Who may change what (every change is audited, in the same transaction):
- people.manage: place and move people, tick "Can open Employees" (people.view only, never people.manage).
- Remove and restore also need staff.approve: removing switches the account off (auth_service.set_status: logged
  out, leads and batch handed back), as Manage employees does, so it is no new power. Restore: admins only (as there).
- Never yourself, and only people below you (auth_service.check_can_manage: the roles rules).
"""

import calendar
from datetime import date, datetime, time, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.permissions import ADMIN_BASE, EMPLOYEE_DEFAULTS, PERMISSIONS, effective_permissions
from app.models.attendance import Attendance
from app.models.shift import Shift
from app.models.user import User
from app.services import attendance_service, audit_service, auth_service, role_service
from app.services.auth import staff as staff_service
from app.services.calendar_service import holiday_set
from app.services.leave import approval

VIEW, MANAGE = "people.view", "people.manage"
UNSET = object()  # "not sent" (a manager of None means "no manager")


def department(name: str | None) -> str | None:
    """The listed spelling of a department ("  sales " -> "Sales"), or None when it is not on the list."""
    key = " ".join((name or "").split()).lower()
    return next((d for d in cfg().people.departments if d.lower() == key), None) if key else None


def is_top(u: User) -> bool:
    """An admin with no manager: the top of the tree (needs no department)."""
    return u.reporting_to is None and u.role == "admin"


def can_open(u: User) -> bool:
    """people.view opens the window; people.manage does too (the Manage tab is inside it)."""
    return bool({VIEW, MANAGE} & set(effective_permissions(u)))


def access_locked(u: User) -> str | None:
    """Why the "Can open" tick can't change their access: 'role' (their role gives people.view), 'manage' (they
    have people.manage, which opens the window too), or None (the tick decides)."""
    if MANAGE in effective_permissions(u):
        return "manage"
    return "role" if VIEW in _from_role(u) else None


def _from_role(u: User) -> set[str]:
    """What their role gives, without their own extra ticks (as effective_permissions works it out)."""
    if u.role_id is not None:
        base = set(u.role_permissions or [])
    else:
        base = set(ADMIN_BASE) if u.role == "admin" else set(EMPLOYEE_DEFAULTS)
    return base & set(PERMISSIONS)


async def placed_now(db: AsyncSession) -> set[int]:
    """Who is in the trees right now (placed_ids: the one rule, for the window and every change alike).
    Pending changes in this session are included (the query flushes them first)."""
    return placed_ids(list(await db.scalars(select(User).where(User.status == "active"))))


async def _nearest_active_manager(db: AsyncSession, start: int | None) -> int | None:
    """Up the chain from `start` to the first active person (None: nobody above is active). Stops on an old loop."""
    seen: set[int] = set()
    while start is not None and start not in seen:
        seen.add(start)
        boss = await db.get(User, start)
        if boss is not None and boss.status == "active":
            return boss.id
        start = boss.reporting_to if boss is not None else None
    return None


def person_out(u: User, placed: set[int]) -> dict:
    return {
        "id": u.id,
        "name": u.name,
        "job_title": u.job_title,
        "status": u.status,
        "department": department(u.branch),
        "manager_id": u.reporting_to,
        "placed": u.id in placed,
        "top": is_top(u),
        "can_open": can_open(u),
    }


async def _target(db: AsyncSession, actor: User, user_id: int, status: str = "active") -> User:
    """The person to change, row locked (roles lock first, as everywhere), after the who-may-change-whom rules."""
    await role_service.lock(db)  # the roles lock, then the protected list as saved now (plan F)
    u = await db.get(User, user_id, with_for_update={"key_share": True}, populate_existing=True)
    if u is None or u.status not in ("active", "disabled"):  # sign-ups are decided in Approvals
        raise AppError(404, "not_found", "Employee not found.")
    auth_service.check_can_manage(actor, u)
    if u.status != status:
        raise AppError(
            409,
            "wrong_status",
            "This person is removed: restore them first."
            if status == "active"
            else "This person is not removed.",
        )
    return u


async def place(db: AsyncSession, actor: User, user_id: int, dept=UNSET, manager_id=UNSET) -> dict:
    """Place or move someone: their department, their manager, or both (what isn't sent stays)."""
    u = await _target(db, actor, user_id)
    before = {"department": u.branch, "manager_id": u.reporting_to}
    if dept is not UNSET:
        name = department(dept)
        if name is None:
            raise AppError(
                422,
                "unknown_department",
                "Pick a department from the list.",
                {"departments": cfg().people.departments},
            )
        u.branch = name
    if manager_id is not UNSET:
        if manager_id is None:
            if u.role != "admin":  # the top of the tree is an admin; everyone else reports to someone
                raise AppError(422, "needs_manager", "Pick who this person reports to.")
        else:
            boss = await staff_service.check_manager(db, u.id, manager_id)
            if boss.id not in await placed_now(db):
                raise AppError(422, "manager_not_placed", f"Place {boss.name} in the hierarchy first.")
        u.reporting_to = manager_id
    after = {"department": u.branch, "manager_id": u.reporting_to}
    if after != before:
        audit_service.record(
            db,
            actor=actor,
            action="people.placed",
            entity_type="user",
            entity_id=u.id,
            before=before,
            after=after,
        )
        if u.reporting_to != before["manager_id"]:
            await approval.manager_changed(db, actor, [u.id])  # their waiting leave goes to the new manager
        await db.commit()
    return person_out(u, await placed_now(db))


async def set_access(db: AsyncSession, actor: User, user_id: int, allowed: bool) -> dict:
    """The "Can open Employees" tick: people.view as the person's own extra. Their role may give it already."""
    await role_service.lock(db)  # the roles lock, then the protected list as saved now (plan F)
    u = await _target(db, actor, user_id)
    if VIEW in _from_role(u):  # an own tick would change nothing now, and outlive a later change of role
        raise AppError(
            409, "from_role", "Their role lets them open Employees: change their role to change this."
        )
    if MANAGE in effective_permissions(u):  # unticking would change nothing: people.manage opens it too
        raise AppError(
            409,
            "has_manage",
            "They can change the hierarchy, which opens Employees: take that away "
            "in their permissions first.",
        )
    role_service.check_can_give(actor, [VIEW], extras=True)  # you can't give what you don't have
    before = sorted(u.permissions or [])
    after = sorted((set(before) | {VIEW}) if allowed else (set(before) - {VIEW}))
    if after != before:
        u.permissions = after
        audit_service.record(
            db,
            actor=actor,
            action="user.permissions_changed",
            entity_type="user",
            entity_id=u.id,
            before={"permissions": before},
            after={"permissions": after},
        )
        await db.commit()
    return person_out(u, await placed_now(db))


async def remove(db: AsyncSession, actor: User, user_id: int) -> dict:
    """Remove someone: the people under them move up to their manager, then their account is switched off
    (auth_service.set_status: logged out, open leads and batch handed back). One transaction: all or nothing."""
    await role_service.lock(db)  # the roles lock, then the protected list as saved now (plan F)
    u = await _target(db, actor, user_id)
    reports = list(
        await db.scalars(
            select(User)
            .where(User.reporting_to == u.id, User.status == "active")
            .order_by(User.id)
            .with_for_update()
        )
    )
    for r in reports:  # moving someone is changing them: the same rules as changing them directly
        try:
            auth_service.check_can_manage(actor, r)
        except AppError as e:
            raise AppError(
                403,
                "report_not_yours",
                f"{r.name} reports to {u.name}, and you can't move {r.name}. "
                f"Ask someone above you to remove {u.name}.",
                {"user_id": r.id},
            ) from e
    # Up the chain to the first active person (their own manager may have been switched off in Manage employees)
    new_boss = await _nearest_active_manager(db, u.reporting_to)
    if reports and new_boss is None:
        raise AppError(
            409,
            "top_has_people",
            f"{u.name} is at the top of the tree. Move the people under them to someone else first.",
            {"people": [r.id for r in reports]},
        )
    for r in reports:
        audit_service.record(
            db,
            actor=actor,
            action="people.manager_moved",
            entity_type="user",
            entity_id=r.id,
            before={"manager_id": u.id},
            after={"manager_id": new_boss, "because": "removed"},
        )
        r.reporting_to = new_boss
    if reports:
        await db.flush()  # before set_status reloads rows (populate_existing)
        await approval.manager_changed(db, actor, [r.id for r in reports])
    await auth_service.set_status(db, actor, u.id, "disabled")  # its own checks and audit row; commits all
    return person_out(u, set()) | {"moved": [r.id for r in reports]}  # switched off: not placed


async def restore(db: AsyncSession, actor: User, user_id: int) -> dict:
    """Bring a removed person back (their account on again). The people who moved up stay where they are; if
    their own manager is no longer active, they wait to be placed."""
    u = await _target(db, actor, user_id, status="disabled")
    if u.reporting_to is not None:
        boss = await db.get(User, u.reporting_to)
        if boss is None or boss.status != "active":
            audit_service.record(
                db,
                actor=actor,
                action="people.manager_cleared",
                entity_type="user",
                entity_id=u.id,
                before={"manager_id": u.reporting_to},
                after={"manager_id": None},
            )
            u.reporting_to = None
            await db.flush()  # before set_status reloads the row (populate_existing)
            await approval.manager_changed(db, actor, [u.id])
    await auth_service.set_status(db, actor, u.id, "active")  # admins only; its own audit row; commits all
    return person_out(u, await placed_now(db))


# ---------- Step 3: what the window shows ----------


def placed_ids(users: list[User]) -> set[int]:
    """Who is in the trees: the tops, then, level by level, active people under someone already in, with a listed
    department. Someone under a switched-off or waiting manager, or in an old loop, never reaches a top: waiting."""
    active = {u.id: u for u in users if u.status == "active"}
    placed = {i for i, u in active.items() if is_top(u)}
    grew = True
    while grew:
        grew = False
        for i, u in active.items():
            if i not in placed and u.reporting_to in placed and department(u.branch) is not None:
                placed.add(i)
                grew = True
    return placed


def birthday_in_days(dob: date | None, today: date) -> int | None:
    """Days to their next birthday (0 = today). 29 Feb is kept on 28 Feb in other years."""
    if dob is None:
        return None

    def on(year: int) -> date:
        return (
            date(year, dob.month, dob.day)
            if (dob.month, dob.day) != (2, 29) or calendar.isleap(year)
            else date(year, 2, 28)
        )

    nxt = on(today.year)
    if nxt < today:
        nxt = on(today.year + 1)
    return (nxt - today).days


def _state(
    u: User, row: Attendance | None, today: date, holiday: bool, now_local: time, shift_start: time
) -> str:
    """Today for one person: present | leave | half_day | not_joined | holiday | off | not_in_yet | absent. A reason
    for leave is never given (others don't need it); someone not in before their shift starts is not absent yet."""
    if row is not None and row.check_in_at is not None:
        return "present"
    if row is not None and row.status in ("leave", "half_day"):
        return row.status
    if u.joined_on and today < u.joined_on:  # as their own week view (attendance_service._day_state)
        return "not_joined"
    if holiday:
        return "holiday"
    if today.weekday() == 6:
        return "off"
    return "not_in_yet" if now_local < shift_start else "absent"


async def overview(db: AsyncSession, viewer: User, now: datetime | None = None) -> dict:
    """The window's data in one answer (one query per table; the trees are built from it on screen).
    Everyone with people.view: the people in the trees, today's state, check-in time, birthday as month-day.
    With people.manage also: who waits to be placed, who was removed, and each person's "Can open" tick."""
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(attendance_service.tz())
    today = local.date()
    mine = effective_permissions(viewer)
    manage = MANAGE in mine
    users = list(
        await db.scalars(select(User).where(User.status.in_(("active", "disabled"))).order_by(User.name))
    )
    rows = {a.user_id: a for a in await db.scalars(select(Attendance).where(Attendance.day == today))}
    starts = {s.id: s.start_time for s in await db.scalars(select(Shift))}
    holiday = today in await holiday_set(db, today.year, today.year)
    default_start = time.fromisoformat(cfg().app.shift_start)
    placed = placed_ids(users)
    days = cfg().people.birthday_days

    def row_of(u: User) -> dict:
        soon = birthday_in_days(u.date_of_birth, today)
        out = {
            "id": u.id,
            "name": u.name,
            "job_title": u.job_title,
            "department": department(u.branch),
            "manager_id": u.reporting_to,
            "top": is_top(u),
            "state": _state(
                u, rows.get(u.id), today, holiday, local.time(), starts.get(u.shift_id) or default_start
            ),
            "check_in": attendance_service.hm(rows[u.id].check_in_at) if u.id in rows else None,
            "birthday": u.date_of_birth.strftime("%m-%d") if u.date_of_birth else None,  # never the year
            "birthday_in_days": soon if soon is not None and soon <= days else None,
        }
        if manage:
            out["can_open"] = can_open(u)
            out["access_locked"] = access_locked(u)  # the tick can't change it: say why
        return out

    def brief(u: User) -> dict:
        return {
            "id": u.id,
            "name": u.name,
            "job_title": u.job_title,
            "department": department(u.branch),
            "manager_id": u.reporting_to,
            "can_open": can_open(u),
        }

    return {
        "today": today.isoformat(),
        "departments": cfg().people.departments,
        "birthday_days": days,
        "birthday_soon_days": cfg().people.birthday_soon_days,
        "can_manage": manage,
        # The same checks as the routes: remove also needs staff.approve, and only an admin turns an account back on
        "can_remove": manage and "staff.approve" in mine,
        "can_restore": manage and "staff.approve" in mine and viewer.role == "admin",
        "people": [row_of(u) for u in users if u.id in placed],
        "waiting": [brief(u) for u in users if manage and u.status == "active" and u.id not in placed],
        "removed": [brief(u) for u in users if manage and u.status == "disabled"],
    }
