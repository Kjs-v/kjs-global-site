"""The User Creation Form (admin): create an account directly, edit one, and the "reporting to" checks."""

import logging
import secrets
from datetime import date, datetime, timezone

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import firebase
from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.core.permissions import EMPLOYEE_DEFAULTS
from app.models.user import User
from app.schemas.auth import UserUpdateIn
from app.services import audit_service, job_title_service, protected_service, role_service
from app.services.auth_service import check_can_manage
from app.services.leave import approval

log = logging.getLogger("app.services.auth_service")  # the name it had before the split


# ---------- User Creation Form (admin) ----------
STAFF_FIELDS = (
    "name",
    "phone",
    "employee_code",
    "branch",
    "role",
    "job_title",
    "reporting_to",
    "date_of_birth",
)


def _staff_view(user: User) -> dict:
    """STAFF_FIELDS for an audit row (a date as text: the row is JSON)."""
    return {k: (v.isoformat() if isinstance(v := getattr(user, k), date) else v) for k in STAFF_FIELDS}


async def _check_staff_details(db: AsyncSession, actor: User, target_id: int | None, data) -> None:
    """Rules shared by create and edit: only an admin makes someone an admin, a job title must be one from
    the list, and "reporting to" must be an active colleague (not the person themselves, and no loop like
    "A reports to B, B reports to A")."""
    if data.role == "admin" and actor.role != "admin":
        raise AppError(403, "forbidden", "Only an admin can give the admin role.")
    if data.job_title:
        name = await job_title_service.find(db, data.job_title)
        if name is None:
            raise AppError(422, "unknown_job_title", "Pick a job title from the list, or add it first.")
        data.job_title = name  # the list's own spelling
    if data.reporting_to is None:  # top of the chain: no manager, so nothing to check
        return
    await check_manager(db, target_id, data.reporting_to)


async def check_manager(db: AsyncSession, target_id: int | None, manager_id: int) -> User:
    """`manager_id` may be `target_id`'s manager: an active colleague, not the person themselves, and no loop
    ("A reports to B, B reports to A"). Shared by Manage employees and the Employees window (people_service).
    Returns the manager."""
    if manager_id == target_id:
        raise AppError(422, "bad_manager", "A person can't report to themselves.")
    boss = await db.get(User, manager_id)
    if boss is None or boss.status != "active":
        raise AppError(422, "bad_manager", "Pick an active colleague for 'Reporting to'.")
    # Walk up the chain from the new manager: reaching this person again would make a loop.
    # A new account (target_id None) can't be anyone's manager yet. `seen` stops on an old bad loop.
    seen, up = set(), boss.reporting_to
    while target_id is not None and up is not None and up not in seen:
        if up == target_id:
            raise AppError(
                422, "bad_manager", "This would make a reporting loop: they already report to this person."
            )
        seen.add(up)
        up = await db.scalar(select(User.reporting_to).where(User.id == up))
    return boss


async def create_user(db: AsyncSession, admin: User, data) -> tuple[User, str]:
    """An account the admin makes directly (no sign-up, no approval step): active at once. A one-time
    password is returned for the admin to pass on; the person changes it on their Profile page. The
    password is set in Firebase (never stored by us); at the first login Firebase asks them to verify
    their email."""
    # The protected list as saved now (plan F), WITHOUT the roles lock: it would be held through the Firebase calls
    await protected_service.load(db)
    if admin.role != "admin":  # an approver only approves sign-ups; an account made here skips that step
        raise AppError(403, "forbidden", "Only an admin can create an account.")
    await _check_staff_details(db, admin, None, data)
    if await db.scalar(select(func.count()).select_from(User).where(User.email == data.email)):
        raise AppError(409, "email_taken", "An account with this email already exists.")
    # The role, decided and checked BEFORE any Firebase call: a refusal leaves no login behind
    new_role = await role_service.new_account_role(db, data.email, admin=data.role == "admin")
    if new_role is not None:
        role_service.check_can_give(admin, role_service.role_permissions(new_role), role=True)
    temp_password = secrets.token_urlsafe(9)  # 12 characters, above the 10 a password needs
    # A sign-up that stopped halfway can leave a Firebase account with this email but no row here: reuse it
    # (new one-time password, switched on), unless it is already the login of another account. Checked
    # BEFORE changing anything, so another person's password is never touched.
    uid = await firebase.uid_by_email(data.email)
    created = uid is None
    if uid is not None:
        if await db.scalar(select(User.id).where(User.firebase_uid == uid)):
            raise AppError(409, "email_taken", "This email's login already belongs to another account.")
        await firebase.reset_account(uid, temp_password, data.name)
    else:
        uid = await firebase.create_user(data.email, temp_password, data.name)
    user = User(
        name=data.name,
        email=data.email,
        phone=data.phone,
        role=data.role,
        status="active",
        password_hash=None,
        firebase_uid=uid,
        permissions=list(EMPLOYEE_DEFAULTS),
        employee_code=data.employee_code,
        branch=data.branch,
        job_title=data.job_title,
        reporting_to=data.reporting_to,
        date_of_birth=data.date_of_birth,
        approved_by=admin.id,
        approved_at=datetime.now(timezone.utc),
    )
    # The form's admin / employee choice -> the Admin role or the default role (until P2's role picker; checked above)
    if new_role is not None:
        role_service.apply_role(user, new_role)
        user.permissions = []  # leads.view comes from the role
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:  # the same email saved at the same moment by another request
        await db.rollback()
        if created:  # no Firebase account of ours left behind without a row (a reused one stays)
            try:
                await firebase.delete_user(uid)
            except Exception as e:  # the admin still gets the real answer, not a 500
                log.warning(
                    "firebase.cleanup_failed", extra={"reason": f"{type(e).__name__}: {str(e)[:200]}"}
                )
        raise AppError(409, "email_taken", "An account with this email already exists.")
    audit_service.record(
        db,
        actor=admin,
        action="user.created",
        entity_type="user",
        entity_id=user.id,
        after={"email": user.email, **_staff_view(user)},
    )
    await db.commit()
    return user, temp_password


async def update_user(db: AsyncSession, admin: User, user_id: int, changes: dict) -> User:
    """Only the fields in `changes` change; the account as a whole is then checked (UserUpdateIn)."""
    await role_service.lock(db)  # the roles lock, then the protected list as saved now (plan F)
    user = await get_or_404(db, User, user_id, "User not found.", with_for_update={"key_share": True})
    check_can_manage(admin, user)
    if admin.role != "admin":  # same rule as approve(): existing accounts are the admin's to change
        raise AppError(403, "forbidden", "Only an admin can change an existing account.")
    try:
        data = UserUpdateIn(**({k: getattr(user, k) for k in STAFF_FIELDS} | changes))
    except ValidationError as e:
        bad = sorted({str(err["loc"][0]) for err in e.errors() if err.get("loc")})
        raise AppError(422, "validation_error", f"Please check: {', '.join(bad)}.", {"fields": bad}) from e
    await _check_staff_details(db, admin, user.id, data)
    before, manager_before = _staff_view(user), user.reporting_to
    role_changed = data.role != user.role
    if role_changed and user.role_id is not None:
        # Someone with a role: the form's admin / employee word would replace their real role (HR, Manager, a custom
        # one) with Admin or Staff. Roles change only in the role picker (PUT /admin/roles/people/{id})
        raise AppError(
            409,
            "use_role_picker",
            "Change this person's role with the role picker, not the admin / employee choice.",
        )
    for k in STAFF_FIELDS:
        setattr(user, k, getattr(data, k))
    role_before = user.role_id
    if role_changed:
        # Only when the choice changed: editing an HR person's phone keeps them HR (their role says "employee" too)
        await role_service.give_new_account_role(db, user, admin=data.role == "admin")
        if user.role_id is not None:
            role_service.check_can_give(admin, user.role_permissions, role=True)
    if user.role_id is not None:
        user.role = role_service.legacy_role(
            user.role_permissions
        )  # follows the role, never the form's word alone
    audit_service.record(
        db,
        actor=admin,
        action="user.updated",
        entity_type="user",
        entity_id=user.id,
        before=before | {"role_id": role_before},
        after=_staff_view(user) | {"role_id": user.role_id},
    )
    if user.reporting_to != manager_before:
        await approval.manager_changed(db, admin, [user.id])  # their waiting leave goes to the new manager
    await db.commit()
    return user
