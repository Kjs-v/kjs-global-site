"""Sign-up -> admin approval -> login -> logout. All business rules for staff accounts.

Passwords live in Firebase Authentication (app/core/firebase.py): the browser signs in with Firebase and
sends us its ID token. Firebase checks passwords, blocks guessing, and sends the "verify your email" and
"reset your password" emails. From the token on, everything is ours: the account row, approval, status,
role, permissions, and the session cookie.

Approvals, the User Creation Form and the profile live in app/services/auth/ (see its __init__).
"""

import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import firebase
from app.core.config import settings
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.core.rate_limit import login_ip_limiter, signup_limiter
from app.core.security import hash_token, new_session_token
from app.models.user import User, UserSession
from app.services import (
    audit_service,
    chat_hub,
    lead_service,
    notification_service,
    role_service,
)
from app.services.assign import work
from app.services.auth._common import _signup_bell, _sync_firebase_disabled
from app.services.leave import approval, changes, credits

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


async def set_status(db: AsyncSession, admin: User, user_id: int, status: str) -> User:
    # Locked: a lead handed to this person right now waits, then sees them switched off (R98, leads.work.assign)
    await role_service.lock(db)  # the roles lock, then the protected list as saved now (plan F)
    # key_share: a leave decision that names them right now can still be saved (it holds the request this waits for)
    user = await get_or_404(
        db, User, user_id, "User not found.", with_for_update={"key_share": True}, populate_existing=True
    )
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
    if before["status"] == "active" and status != "active":
        await credits.switched_off(db, user)
    user.status = status
    returned = leads_back = 0
    if status != "active":
        await db.execute(delete(UserSession).where(UserSession.user_id == user.id))  # log them out
        # Their open batch would be stuck for ever (only they can work on it) and hidden (CR9): its
        # unfinished buyers go back to "new" for the next person, and the batch is marked "returned".
        returned = await work.return_open_batch(db, user.id)
        # Their open leads would wait for ever on someone who can't log in (R98): back to unassigned
        leads_back = await lead_service.return_open_leads(db, admin, user)
        await changes.employee_left(db, admin, user.id)  # their own waiting leave is cancelled
        await approval.approver_left(db, admin, user.id)  # leave waiting for their yes goes to HR
    elif before["status"] != "active":
        await credits.back_again(db, user.id)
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
