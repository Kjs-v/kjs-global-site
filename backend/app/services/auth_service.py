"""Sign-up -> admin approval -> login -> logout. All business rules for staff accounts.

Passwords live in Firebase Authentication (app/core/firebase.py): the browser signs in with Firebase and
sends us its ID token. Firebase checks passwords, blocks guessing, and sends the "verify your email" and
"reset your password" emails. From the token on, everything is ours: the account row, approval, status,
role, permissions, and the session cookie.
"""

import logging
import secrets
import time
from datetime import date, datetime, timedelta, timezone

from pydantic import ValidationError
from sqlalchemy import String, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import firebase
from app.core.config import settings
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.permissions import EMPLOYEE_DEFAULTS, PERMISSIONS, effective_permissions
from app.core.rate_limit import login_ip_limiter, signup_limiter
from app.core.security import hash_token, new_session_token
from app.models.audit import AuditLog
from app.models.user import User, UserSession
from app.schemas.auth import UserOut, UserUpdateIn
from app.services import (
    assign_service,
    audit_service,
    chat_hub,
    file_service,
    job_title_service,
    lead_service,
    notification_service,
    protected_service,
    role_service,
)

log = logging.getLogger(__name__)

# "Password changed" must come from a sign-in made just now (the browser signs in again with the current
# password first), so a stolen, older token can't be used to log the real person out of everywhere.
FRESH_SIGN_IN_SECONDS = 5 * 60
BAD_TOKEN = "Your sign-in has expired. Please log in again."


async def _claims(token: str, net: str | None) -> dict:
    """Checks the Firebase ID token. Too many bad tokens from one network = 429 (guessing / replaying)."""
    if login_ip_limiter.blocked(net):
        raise AppError(429, "too_many", "Too many requests. Please try again later or WhatsApp us.")
    try:
        claims = await firebase.verify_token(token)
    except firebase.BadToken as e:
        login_ip_limiter.hit(net)
        log.warning("auth.bad_token", extra={"reason": str(e)})
        raise AppError(401, "bad_token", BAD_TOKEN) from e
    if not claims.get("email"):
        raise AppError(401, "bad_token", BAD_TOKEN)
    return claims


def _signup_bell(user_id: int) -> str:
    return f"/admin/approvals?signup={user_id}"


async def _ring_approvers(db: AsyncSession, user: User) -> None:
    who = set(await notification_service.users_with(db, "staff.approve")) - {user.id}
    notification_service.notify(
        db, who, "staff.signup", f"New sign-up waiting: {user.name}", user.email, _signup_bell(user.id)
    )


async def signup(
    db: AsyncSession, id_token: str, name: str, phone: str, ip_hash: str | None, rate_key: str | None = None
) -> User:
    """A new person (already signed up in Firebase by the browser) waits for admin approval."""
    signup_limiter.check(rate_key or ip_hash)
    claims = await _claims(id_token, rate_key or ip_hash)
    email = (
        claims["email"].strip().lower()
    )  # from the token, not the form: it is the Firebase account's email
    existing = await db.scalar(select(User).where(User.email == email))
    if existing is not None:
        if existing.firebase_uid is None:
            # An account from before Firebase: it is linked at its first login, once the email is verified
            # (login() below). Nothing to save now; the person is told to verify, then log in.
            return existing
        if existing.firebase_uid == claims["uid"] and existing.status == "pending":
            # The same person again (the first answer got lost, or a second click): it already worked
            return existing
        raise AppError(409, "email_taken", "An account with this email already exists.")
    user = User(
        name=name.strip(),
        email=email,
        phone=phone.strip() or None,
        password_hash=None,
        firebase_uid=claims["uid"],
        role="employee",
        status="pending",
        permissions=[],
    )
    await role_service.give_new_account_role(
        db, user
    )  # the default role (Staff at the start), if roles exist
    db.add(user)
    try:
        await db.flush()  # gives user.id, still inside the transaction
    except IntegrityError:  # the same person signing up twice at the same moment
        await db.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists.")
    audit_service.record(
        db,
        actor=None,
        action="user.signed_up",
        entity_type="user",
        entity_id=user.id,
        after={"email": user.email, "name": user.name},
        ip_hash=ip_hash,
    )
    await _ring_approvers(db, user)
    await db.commit()
    return user


NOT_VERIFIED = "Please verify your email first: open the link we emailed you."


async def login(
    db: AsyncSession, id_token: str, ip_hash: str | None = None, rate_key: str | None = None
) -> tuple[User, str]:
    claims = await _claims(id_token, rate_key or ip_hash)
    # Anyone can make a Firebase account with any email; only a verified one proves the inbox is theirs.
    # config/app.ini require_verified_email = false lets an account made through sign-up (and approved by an
    # admin) in without it, for now. Linking an OLD account by its email (user None here) always needs a
    # verified email: otherwise anyone could take over e.g. the first admin with an unverified Firebase account.
    user = await db.scalar(select(User).where(User.firebase_uid == claims["uid"]))
    if not claims.get("email_verified") and (user is None or cfg().app.require_verified_email):
        raise AppError(403, "email_not_verified", NOT_VERIFIED)
    if user is None:
        user = await _link_old_account(db, claims, ip_hash)
    if user.status == "pending":
        raise AppError(403, "pending_approval", "Your account is waiting for admin approval.")
    if user.status == "rejected":
        raise AppError(403, "rejected", "Your sign-up was not approved. Please contact the admin.")
    if user.status != "active":
        raise AppError(403, "disabled", "Your account is disabled. Please contact the admin.")

    # The password was changed in Firebase (e.g. "Forgot password?") after some of this person's sessions
    # began: those end now, so a reset logs out the other devices. (A reset never reaches our API itself, so
    # this happens at the next login. Firebase keeps the time in whole seconds.)
    valid_after_ms = claims.get("valid_after_ms") or 0
    _remember_valid_after(user, valid_after_ms)
    if valid_after_ms:
        cutoff = datetime.fromtimestamp(valid_after_ms / 1000, tz=timezone.utc)
        ended = (
            await db.execute(
                delete(UserSession).where(UserSession.user_id == user.id, UserSession.created_at < cutoff)
            )
        ).rowcount
        if ended:
            log.info("auth.old_sessions_ended", extra={"login_user_id": user.id, "sessions": ended})
    await role_service.at_login(db, user)
    token = await _new_session(db, user)
    audit_service.record(
        db, actor=user, action="auth.login_ok", entity_type="user", entity_id=user.id, ip_hash=ip_hash
    )
    await db.commit()
    log.info("auth.login_ok", extra={"login_user_id": user.id})
    return user, token


def _remember_valid_after(user: User, valid_after_ms: int) -> None:
    """Fresh from Firebase (the token check just looked): saves session_user() a Google call (core/deps.py)."""
    user.firebase_valid_after = (
        datetime.fromtimestamp(valid_after_ms / 1000, tz=timezone.utc) if valid_after_ms else None
    )
    user.firebase_checked_at = datetime.now(timezone.utc)


async def _new_session(db: AsyncSession, user: User) -> str:
    """Adds a session (the caller commits) and returns its token for the cookie. Housekeeping: drops this
    person's expired sessions."""
    token = new_session_token()
    now = datetime.now(timezone.utc)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=now,
            expires_at=now + timedelta(days=settings.SESSION_DAYS),
        )
    )
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at < now))
    return token


async def _link_old_account(db: AsyncSession, claims: dict, ip_hash: str | None) -> User:
    """First Firebase login of an account made before Firebase (same email, now verified): it keeps its
    history (leads, attendance, chats). An employee waits for an admin's approval again; an admin stays
    active (nobody else could approve the first admin).
    Also: an account whose Firebase login was deleted (e.g. in the Firebase console) and made again with the
    same email. Without this, login said "please sign up" and sign-up said "already exists"."""
    email = claims["email"].strip().lower()
    user = await db.scalar(
        select(User).where(User.email == email, User.firebase_uid.is_(None)).with_for_update()
    )
    relinked_from = None
    if user is None:
        # Two logins at the same moment (double-click, two devices): the other one may have just linked it
        linked = await db.scalar(select(User).where(User.firebase_uid == claims["uid"]))
        if linked is not None:
            return linked
        user = await _account_with_a_deleted_login(db, email)
        if user is None:
            raise AppError(
                403, "no_account", "There's no staff account for this email yet. Please sign up first."
            )
        relinked_from = user.firebase_uid
        # The old login's sessions and its "password changed" time belonged to the deleted account
        await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
        user.firebase_valid_after = user.firebase_checked_at = None
    before = {"status": user.status} | ({"firebase_uid": relinked_from} if relinked_from else {})
    user.firebase_uid = claims["uid"]
    if user.role != "admin" and user.status == "active":
        user.status = "pending"
    if user.status == "pending":
        await _ring_approvers(db, user)
    audit_service.record(
        db,
        actor=None,
        action="user.linked_firebase",
        entity_type="user",
        entity_id=user.id,
        before=before,
        after={"status": user.status},
        ip_hash=ip_hash,
    )
    await db.commit()
    return user


async def _account_with_a_deleted_login(db: AsyncSession, email: str) -> User | None:
    """The row with this email, if its Firebase login no longer exists in Firebase. A login that still
    exists is someone's real login: never taken over. Google down = 503 (asked again at the next login)."""
    user = await db.scalar(
        select(User).where(User.email == email, User.firebase_uid.is_not(None)).with_for_update()
    )
    if user is None or await firebase.tokens_valid_after_ms(user.firebase_uid) is not None:
        return None
    return user


async def logout(db: AsyncSession, token: str | None) -> None:
    if token:
        await db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
        await db.commit()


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


def check_can_manage(actor: User, target: User) -> None:
    """Roles rules 4 and 2 (role_service): nobody changes their own account here, and only people below you (an
    admin can't change another admin; only the super admin changes anyone). A sign-up still waiting for approval
    has no access yet: approve() and reject() have their own rules for it."""
    if target.id == actor.id:
        raise AppError(422, "self_change", "You can't change your own account.")
    if target.status == "pending":
        if target.role_id is not None:  # its role (the default one at sign-up) must be within yours
            role_service.check_can_give(actor, target.role_permissions, role=True)
        return
    role_service.check_can_change(actor, target)


async def approve(db: AsyncSession, admin: User, user_id: int, permissions: list[str]) -> User:
    await protected_service.load(db)  # the protected list as saved now (plan F), never a stale copy
    await role_service.lock(db)  # before the person's row, as everywhere (no deadlock with a role save)
    user = await db.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None:
        raise AppError(404, "not_found", "User not found.")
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
    await protected_service.load(db)  # the protected list as saved now (plan F), never a stale copy
    user = await db.get(User, user_id, with_for_update=True)
    if user is None:
        raise AppError(404, "not_found", "User not found.")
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
    await protected_service.load(db)  # the protected list as saved now (plan F), never a stale copy
    if admin.role != "admin":
        raise AppError(403, "forbidden", "Only an admin can change permissions.")
    unknown = sorted(p for p in permissions if p not in PERMISSIONS)
    if unknown:
        raise AppError(422, "unknown_permission", "Unknown permission.", {"unknown": unknown})
    user = await db.get(User, user_id, with_for_update=True)
    if user is None:
        raise AppError(404, "not_found", "User not found.")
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


async def set_status(db: AsyncSession, admin: User, user_id: int, status: str) -> User:
    # Locked: a lead handed to this person right now waits, then sees them switched off (R98, lead_service.assign)
    await protected_service.load(db)  # the protected list as saved now (plan F), never a stale copy
    await role_service.lock(db)  # before the person's row: the same order as a role save (no deadlock)
    user = await db.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None:
        raise AppError(404, "not_found", "User not found.")
    check_can_manage(admin, user)
    if user.status in ("pending", "rejected"):
        # A sign-up is decided with Approve (which sets permissions) or Reject, never switched on directly
        raise AppError(409, "not_approved", "Approve or reject this sign-up first.")
    if status != "active":
        await role_service.check_not_last_super_admin(db, user)
    if admin.role != "admin" and status == "active":
        # Turning an account back on brings back all its old permissions, so only an admin may.
        # (A non-admin approver activates new sign-ups through approve(), with its checks.)
        raise AppError(403, "forbidden", "Only an admin can turn an account back on.")
    before = {"status": user.status}
    user.status = status
    returned = leads_back = 0
    if status != "active":
        await db.execute(delete(UserSession).where(UserSession.user_id == user.id))  # log them out
        # Their open batch would be stuck for ever (only they can work on it) and hidden (CR9): its
        # unfinished buyers go back to "new" for the next person, and the batch is marked "returned".
        returned = await assign_service.return_open_batch(db, user.id)
        # Their open leads would wait for ever on someone who can't log in (R98): back to unassigned
        leads_back = await lead_service.return_open_leads(db, admin, user)
    audit_service.record(
        db,
        actor=admin,
        action=f"user.{status}",
        entity_type="user",
        entity_id=user.id,
        before=before,
        after={"status": status}
        | ({"buyers_returned": returned} if returned else {})
        | ({"leads_unassigned": leads_back} if leads_back else {}),
    )
    await db.commit()
    if status != "active":
        await chat_hub.hub.kick(user.id)  # close their open chat tabs now, not at the next ping
    await _sync_firebase_disabled(user, status != "active")
    return user


async def _sync_firebase_disabled(user: User, disabled: bool) -> None:
    """Firebase too: a disabled person can't even sign in there. Our database stays the real check (login()
    refuses any status but "active"), so a Firebase error here is only logged, never blocks the change."""
    if not user.firebase_uid or not firebase.enabled():
        return
    try:
        await firebase.set_disabled(user.firebase_uid, disabled)
    except Exception as e:
        log.warning(
            "firebase.disable_failed",
            extra={"target_user_id": user.id, "reason": f"{type(e).__name__}: {str(e)[:200]}"},
        )


async def ensure_admin(db: AsyncSession, email: str, password: str, name: str = "Admin") -> bool:
    """Create the first admin if missing (here and in Firebase). Returns True if created. Used by app.seed.
    Without Firebase set up (local development), the row is made unlinked: the first Firebase login with
    this verified email links it."""
    email = email.lower()
    if await db.scalar(select(User).where(User.email == email)):
        return False
    uid = await firebase.ensure_user(email, password, name) if firebase.enabled() else None
    admin = User(
        name=name,
        email=email,
        password_hash=None,
        firebase_uid=uid,
        role="admin",
        status="active",
        permissions=[],
    )
    await role_service.give_new_account_role(
        db, admin, admin=True
    )  # Admin; Super admin for tech@kjsindia.com
    db.add(admin)
    await db.flush()
    audit_service.record(
        db,
        actor=None,
        action="user.admin_created",
        entity_type="user",
        entity_id=admin.id,
        after={"email": email},
    )
    await db.commit()
    return True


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
    await protected_service.load(db)  # the protected list as saved now (plan F), never a stale copy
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
    await protected_service.load(db)  # the protected list as saved now (plan F), never a stale copy
    await role_service.lock(db)  # before the person's row: the same order as a role save (no deadlock)
    user = await db.get(User, user_id, with_for_update=True)
    if user is None:
        raise AppError(404, "not_found", "User not found.")
    check_can_manage(admin, user)
    if admin.role != "admin":  # same rule as approve(): existing accounts are the admin's to change
        raise AppError(403, "forbidden", "Only an admin can change an existing account.")
    try:
        data = UserUpdateIn(**({k: getattr(user, k) for k in STAFF_FIELDS} | changes))
    except ValidationError as e:
        bad = sorted({str(err["loc"][0]) for err in e.errors() if err.get("loc")})
        raise AppError(422, "validation_error", f"Please check: {', '.join(bad)}.", {"fields": bad}) from e
    await _check_staff_details(db, admin, user.id, data)
    before = _staff_view(user)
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
    await db.commit()
    return user


# Profile photos are files owned by the user ("user", "<id>"). Every staff member may see them (they show
# next to names); only the person or someone who manages staff may upload one. The account must exist, and
# an admin's photo is only an admin's to change (same rule as "only an admin makes someone an admin").
async def _photo_access(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    if action == "read":
        return True
    if owner_id == str(user.id):
        return True
    if "staff.approve" not in effective_permissions(user) or not owner_id.isdigit():
        return False
    owner = await db.get(User, int(owner_id))
    if owner is None:
        return False
    try:  # the same rule as every other change to a person: only people below you (roles rule 2)
        role_service.check_can_change(user, owner)
    except AppError:
        return False
    return True


# Pictures only (TC-PROF-06): a GIF, PDF or video is refused, not saved as a broken "photo"
file_service.register_owner(
    "user", _photo_access, types={"jpg", "jpeg", "png", "webp"}, shrink=True
)  # small, no GPS (R43)


# ---------- Profile ----------
async def profile_out(db: AsyncSession, u: User) -> dict:
    boss = await db.get(User, u.reporting_to) if u.reporting_to else None
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "phone": u.phone or "",
        "role": u.role,
        "categories": u.categories or [],
        "notify_email": u.notify_email,
        "notify_whatsapp": u.notify_whatsapp,
        # Set by the admin; shown read-only on the profile
        "employee_code": u.employee_code,
        "branch": u.branch,
        "job_title": u.job_title,
        "reporting_to_name": boss.name if boss else "",
    }


async def update_profile(db: AsyncSession, user: User, changes: dict) -> dict:
    before = {k: getattr(user, k) for k in changes}
    for k, v in changes.items():
        setattr(user, k, v.strip() if isinstance(v, str) else v)
    audit_service.record(
        db,
        actor=user,
        action="user.profile",
        entity_type="user",
        entity_id=user.id,
        before=before,
        after=changes,
    )
    await db.commit()
    return await profile_out(db, user)


async def password_changed(
    db: AsyncSession, id_token: str, ip_hash: str | None = None, rate_key: str | None = None
) -> str:
    """The browser has just changed the password in Firebase (after signing in again with the current one).
    Here: log out every browser of this person, and give THIS one a new session (returned token).
    The person is found from the fresh sign-in, not the old session cookie: that session began before the
    change, so the session check would already end it (see the route)."""
    claims = await _claims(id_token, rate_key or ip_hash)
    if time.time() - claims.get("auth_time", 0) > FRESH_SIGN_IN_SECONDS:
        raise AppError(401, "bad_token", "Please type your current password again.")
    user = await db.scalar(select(User).where(User.firebase_uid == claims["uid"]))
    if user is None or user.status != "active":
        raise AppError(401, "not_logged_in", "Your session has ended. Please log in again.")
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    _remember_valid_after(user, claims.get("valid_after_ms") or 0)
    token = await _new_session(db, user)
    audit_service.record(
        db, actor=user, action="user.password_changed", entity_type="user", entity_id=user.id, ip_hash=ip_hash
    )
    await db.commit()
    log.info("auth.password_changed")
    return token
