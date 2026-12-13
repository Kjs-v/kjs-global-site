"""Sign-ups: the lists for the Approvals page, approve, reject, and changing an approved person's permissions."""

from datetime import datetime, timezone

from sqlalchemy import String, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.core.permissions import EMPLOYEE_DEFAULTS, PERMISSIONS
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.auth import UserOut
from app.services import audit_service, notification_service, role_service
from app.services.auth._common import _signup_bell, _sync_firebase_disabled
from app.services.auth_service import check_can_manage


async def list_users(db: AsyncSession, status: str | None) -> list[User]:
    q = select(User).order_by(User.created_at.desc())
    if status:
        q = q.where(User.status == status)
    return list((await db.scalars(q)).all())


async def decided(db: AsyncSession, status: str, limit: int = 200) -> list[dict]:
    """Decided sign-ups for the Approvals page, newest decision first, each with `decided_by_name`.
    "approved": accounts that really went through Approve (the activity log has "user.approved"), still
    listed if disabled later; accounts an admin created directly never were sign-ups, so they are left out.
    "rejected": rejected sign-ups. Admins are left out (nobody approves them)."""
    q = select(User).where(User.role == "employee")
    if status == "approved":
        approved_ids = select(AuditLog.entity_id).where(
            AuditLog.entity_type == "user", AuditLog.action == "user.approved"
        )
        q = q.where(User.status.in_(("active", "disabled")), func.cast(User.id, String).in_(approved_ids))
    else:
        q = q.where(User.status == status)
    rows = (
        await db.scalars(q.order_by(User.approved_at.desc().nulls_last(), User.id.desc()).limit(limit))
    ).all()
    ids = {u.approved_by for u in rows if u.approved_by}
    names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(ids)))).all()) if ids else {}
    return [
        UserOut.model_validate(u).model_dump() | {"decided_by_name": names.get(u.approved_by, "")}
        for u in rows
    ]


async def approve(db: AsyncSession, admin: User, user_id: int, permissions: list[str]) -> User:
    await role_service.lock(db)  # the roles lock, then the protected list as saved now (plan F)
    user = await get_or_404(
        db, User, user_id, "User not found.", with_for_update=True, populate_existing=True
    )
    unknown = [p for p in permissions if p not in PERMISSIONS]
    if unknown:
        raise AppError(422, "unknown_permission", "Unknown permission.", {"unknown": unknown})
    check_can_manage(admin, user)
    role_service.check_can_give(
        admin, permissions, extras=True, before=user.permissions
    )  # the extra ticks (their role: check_can_manage); a protected one taken away is checked too
    if admin.role != "admin":
        # A non-admin approver only approves NEW sign-ups (not re-enable or re-permission anyone),
        # and can't hand out more than they have themselves.
        if user.status != "pending":
            raise AppError(403, "forbidden", "Only an admin can change an existing account.")
        # (what they may give: role_service.check_can_give above, the baseline leads.view not counted)
    before = {"status": user.status, "permissions": user.permissions}
    user.status = "active"
    # With a role, leads.view comes from it (a role without it really takes it away); no role: the old rule
    user.permissions = (
        sorted(set(permissions))
        if user.role_id is not None
        else sorted(set(EMPLOYEE_DEFAULTS) | set(permissions))
    )
    user.approved_by = admin.id
    user.approved_at = datetime.now(timezone.utc)
    user.rejection_reason = None  # a rejected sign-up approved later (admin only, checked above)
    audit_service.record(
        db,
        actor=admin,
        action="user.approved",
        entity_type="user",
        entity_id=user.id,
        before=before,
        after={"status": user.status, "permissions": user.permissions},
    )
    await notification_service.settle(db, "staff.signup", _signup_bell(user.id))
    await db.commit()
    # An admin may approve an account that was disabled (and so disabled in Firebase too): switch it back on.
    # Only then: other accounts were never disabled there (one Google call less per approval). If someone
    # disabled it in the Firebase console by hand, disable + re-enable it here to fix that.
    if before["status"] == "disabled":
        await _sync_firebase_disabled(user, False)
    return user


async def reject(db: AsyncSession, approver: User, user_id: int, reason: str) -> User:
    """Reject a new sign-up (anyone who may approve). The reason is kept and shown in the Rejected list;
    the person can't log in. An admin can still approve them later (approve() accepts a rejected account
    from an admin only)."""
    await role_service.lock(db)  # the roles lock, then the protected list as saved now (plan F)
    user = await get_or_404(db, User, user_id, "User not found.", with_for_update=True)
    check_can_manage(approver, user)
    if user.status != "pending":
        raise AppError(409, "not_pending", "Only a sign-up waiting for approval can be rejected.")
    user.status = "rejected"
    user.rejection_reason = reason.strip()
    user.approved_by = approver.id  # "decided by": status says it was a rejection
    user.approved_at = datetime.now(timezone.utc)
    audit_service.record(
        db,
        actor=approver,
        action="user.rejected",
        entity_type="user",
        entity_id=user.id,
        before={"status": "pending"},
        after={"status": "rejected", "reason": user.rejection_reason},
    )
    await notification_service.settle(db, "staff.signup", _signup_bell(user.id))
    await db.commit()
    return user


async def set_permissions(db: AsyncSession, admin: User, user_id: int, permissions: list[str]) -> User:
    """Change what an approved employee may do (Manage employees). Admin only. Takes effect on their next
    request: permissions are read from the database every time. leads.view always stays."""
    await role_service.lock(db)  # the roles lock, then the protected list as saved now (plan F)
    if admin.role != "admin":
        raise AppError(403, "forbidden", "Only an admin can change permissions.")
    unknown = sorted(p for p in permissions if p not in PERMISSIONS)
    if unknown:
        raise AppError(422, "unknown_permission", "Unknown permission.", {"unknown": unknown})
    user = await get_or_404(db, User, user_id, "User not found.", with_for_update=True)
    check_can_manage(admin, user)
    role_service.check_can_give(admin, permissions, extras=True, before=user.permissions)
    if user.role == "admin":
        raise AppError(
            422,
            "admin_has_all",
            "An admin's access comes from their role: give a role that has this permission (Settings > Roles).",
        )
    if user.status not in ("active", "disabled"):
        raise AppError(409, "not_approved", "Approve the sign-up first; permissions are chosen there.")
    before = sorted(user.permissions or [])
    after = (
        sorted(set(permissions))
        if user.role_id is not None
        else sorted(set(EMPLOYEE_DEFAULTS) | set(permissions))
    )
    if after != before:
        user.permissions = after
        audit_service.record(
            db,
            actor=admin,
            action="user.permissions_changed",
            entity_type="user",
            entity_id=user.id,
            before={"permissions": before},
            after={"permissions": after},
        )
        await db.commit()
    return user
