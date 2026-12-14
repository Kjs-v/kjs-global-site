"""Helpers shared by auth_service and the auth modules: the approvals bell link, Firebase disable."""

import logging

from app.core import firebase
from app.models.user import User

log = logging.getLogger("app.services.auth_service")  # the name it had before the split


def _signup_bell(user_id: int) -> str:
    return f"/admin/approvals?signup={user_id}"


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
