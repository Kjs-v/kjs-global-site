from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.config.ini import cfg
from app.core.database import get_db
from app.core.deps import CSRF_HEADER, current_user, visitor_keys
from app.core.errors import AppError
from app.core.modules import running, visible_to
from app.core.permissions import effective_permissions
from app.models.role import Role
from app.models.user import User
from app.schemas.auth import LoginIn, MeOut, PasswordChangedIn, SignupIn
from app.schemas.common import OneLine, RequiredPhone
from app.services import auth_service, bot_ai
from app.services.auth import profile as profile_service

router = APIRouter()


async def _me(db: AsyncSession, user: User) -> MeOut:
    # The frontend checks permissions, never role names: the role's name is only shown
    role = await db.get(Role, user.role_id) if user.role_id is not None else None
    return MeOut(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        role_name=role.name if role else None,
        permissions=sorted(effective_permissions(user)),
        modules=visible_to(user) | {"bot_ai": bot_ai.ready(user)},
        limits=portal_limits(),
        new_look=cfg().portal.new_look,
        theme=user.theme,
        theme_toggle=cfg().portal.theme_toggle,
        draft_hours=cfg().portal.draft_hours,
        photo_file_id=await profile_service.photo_id(db, user.id),
    )


def portal_limits() -> dict[str, int]:
    """Limits the portal pages check before sending (the server checks them again)."""
    c = cfg()
    return {
        "chat_body_max": c.chat.body_max,
        "chat_page_max": c.chat.page_max,
        "popup_max": c.notifications.popup_max,
        "popup_seconds": c.notifications.popup_seconds,
        "confirm_seconds": c.notifications.confirm_seconds,
        "hidden_check_seconds": c.notifications.hidden_check_seconds,
        "mention_sound": int(c.notifications.mention_sound),  # 1 = on (the limits are all numbers)
        "bell_shake_seconds": c.notifications.bell_shake_seconds,
        "complaint_min_title_words": c.complaints.min_title_words,
        "complaint_min_description_words": c.complaints.min_description_words,
        "leads_page_employee": c.leads.employee_page_size,
        "lead_min_fields": c.leads.min_fields,
        "ticket_min_title_words": c.tickets.min_title_words,
        "ticket_min_description_words": c.tickets.min_description_words,
        "ticket_body_max": c.tickets.body_max,
        "ticket_reason_max": c.tickets.reason_max,
        "leave_setup": int(running("leave")),  # 1 = HR's leave page works (staff see nothing before `on`)
        "ticket_panel_width": c.tickets.panel_width,
        "ticket_panel_width_min": c.tickets.panel_width_min,
        "ticket_panel_width_max": c.tickets.panel_width_max,
    }


@router.post("/signup", status_code=201)
async def signup(data: SignupIn, request: Request, db: AsyncSession = Depends(get_db)):
    """After the browser made the Firebase account (and asked Firebase to send the verify-email link)."""
    await auth_service.signup(db, data.id_token, data.name, data.phone, *visitor_keys(request))
    verify = cfg().app.require_verified_email  # false: no verify email is sent (config/app.ini)
    return {
        "status": "pending",
        "verify_email": verify,
        "message": "Account created. Verify your email (we sent a link), then an admin will approve it."
        if verify
        else "Account created. An admin will approve it.",
    }


@router.post("/login", response_model=MeOut)
async def login(data: LoginIn, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    user, token = await auth_service.login(db, data.id_token, *visitor_keys(request))
    _set_session_cookie(response, token)
    return await _me(db, user)


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        settings.SESSION_COOKIE_NAME,
        token,
        max_age=settings.SESSION_DAYS * 86400,
        httponly=True,  # JavaScript can't read it, so an XSS bug can't steal it
        samesite="lax",  # not sent on cross-site POSTs
        secure=settings.is_production,  # HTTPS-only in production
        path="/",
    )


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    await auth_service.logout(db, request.cookies.get(settings.SESSION_COOKIE_NAME))
    response.delete_cookie(settings.SESSION_COOKIE_NAME, path="/")


@router.get("/me", response_model=MeOut)
async def me(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await _me(db, user)


class ProfileIn(BaseModel):
    name: OneLine | None = Field(default=None, min_length=2, max_length=100)
    phone: RequiredPhone | None = Field(default=None, max_length=20)  # None = leave as is; can't be cleared
    notify_email: bool | None = None
    notify_whatsapp: bool | None = None
    theme: Literal["light", "dark"] | None = None  # the portal's colours for me


@router.get("/profile")
async def profile(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await profile_service.profile_out(db, user)


@router.patch("/profile")
async def update_profile(
    data: ProfileIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await profile_service.update_profile(
        db, user, data.model_dump(exclude_unset=True, exclude_none=True)
    )


@router.post("/password", status_code=204)
async def password_changed(
    data: PasswordChangedIn, request: Request, response: Response, db: AsyncSession = Depends(get_db)
):
    """Called right after the browser changed the password in Firebase: logs out every other browser, and
    gives this one a new session cookie.
    No current_user here on purpose: the password has just changed in Firebase, so the session check
    (core/deps.py) would end THIS browser's session too, before we can give it a new one (review of #77).
    The fresh Firebase sign-in in the body proves who it is, the same way /login does."""
    if not request.headers.get(CSRF_HEADER):
        raise AppError(403, "csrf", "Missing request header.")
    token = await auth_service.password_changed(db, data.id_token, *visitor_keys(request))
    _set_session_cookie(response, token)
