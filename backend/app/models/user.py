from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)  # stored lower-case
    phone: Mapped[str | None] = mapped_column(String(20))
    # Old password logins only (before Firebase, 13 Nov 2026). New accounts: None; Firebase keeps passwords.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # The Firebase Authentication account this person signs in with (None = an old account, not linked yet)
    firebase_uid: Mapped[str | None] = mapped_column(String(128), unique=True)
    # When the Firebase password last changed (a reset too): sessions begun before it have ended.
    # Refreshed from Firebase at most every few minutes (core/deps.py session_user).
    firebase_valid_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    firebase_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # admin | employee. Since roles (Part 3) it follows the role: "admin" when the role gives every permission (Super
    # admin, Admin), else "employee"; kept in step by role_service, so the old checks (user.role == "admin") still mean
    # "full access". Kept for one release after roles, so a rollback works.
    role: Mapped[str] = mapped_column(String(20), default="employee")
    status: Mapped[str] = mapped_column(
        String(20), default="pending"
    )  # pending | active | disabled | rejected
    # Extra permission keys for this person, on top of their role (see app/core/permissions.py)
    permissions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Their role (roles table) and a copy of its permissions, refreshed in the same transaction whenever the role or
    # its permissions change (role_service), so effective_permissions() needs no database read. None: no role yet
    # (the old rule from `role` applies)
    role_id: Mapped[int | None] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), index=True)
    role_permissions: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    # Product categories this person works on (auto-assign gives records only from these)
    categories: Mapped[list[str]] = mapped_column(JSONB, default=list)
    notify_email: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False)  # opt-in (after Meta verification)
    # The staff portal's colours for this person: light | dark (Profile page switch, portal.ini theme_toggle).
    # Kept on the account, so it follows them to every browser and device.
    theme: Mapped[str] = mapped_column(String(10), default="light", server_default="light")
    joined_on: Mapped[date | None] = mapped_column(Date, default=date.today)
    shift_id: Mapped[int | None] = mapped_column(ForeignKey("shifts.id", ondelete="SET NULL"), nullable=True)
    # Set by the admin (User Creation Form). Staff see them on their profile but can't change them.
    employee_code: Mapped[str] = mapped_column(String(40), default="")
    branch: Mapped[str] = mapped_column(String(80), default="")  # shown as "Department"
    # A label from job_titles ("Sales Executive"); gives no access (permissions do)
    job_title: Mapped[str] = mapped_column(String(60), default="", server_default="")
    reporting_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # Set by the admin. Others see only the day and month (Employees window > Upcoming birthdays). None = not given.
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    # Who approved or rejected the sign-up, and when (status tells which)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(500))


class UserSession(Base):
    """A logged-in browser. The cookie holds a random token; we store only its hash."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AvailabilityLog(Base, TimestampMixin):
    __tablename__ = "availability_log"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    value: Mapped[bool] = mapped_column(Boolean)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
