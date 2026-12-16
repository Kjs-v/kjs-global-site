from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ScreenSettings(Base):
    """What the office TV shows (one row, id 1), saved from Super admin > Manage dashboard: pages, rotation, pop-ups,
    the "Working on now" panel and the sales targets. `version` goes up on every save, so two super admins editing
    at once can't overwrite each other."""

    __tablename__ = "screen_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ScreenDevice(Base):
    """A TV connected with a pairing code (Super admin > Manage dashboard > TV devices). Not a user: it never counts
    as staff, gets no leads or tickets and is not in chat. Its key opens the /screen numbers only. Only the key's
    SHA-256 is stored; switching it off (revoked_at) refuses the key at once."""

    __tablename__ = "screen_devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    key_hash: Mapped[str | None] = mapped_column(String(64), unique=True)  # set when the TV picks its key up
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ScreenPairing(Base):
    """One "Connect this TV" code. The TV holds a secret (only its SHA-256 here) that alone can pick up the key once
    the super admin enters the code. Codes are single use and short-lived; old rows are deleted."""

    __tablename__ = "screen_pairings"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(6), index=True)
    secret_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    device_id: Mapped[int | None] = mapped_column(ForeignKey("screen_devices.id", ondelete="CASCADE"))
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ScreenPerson(Base):
    """Who shows in the TV's "Working on now" list (Manage dashboard > People). No row = shown, with what they work on
    (a new person is shown by default). show = in the list at all; show_work = their picked-up ticket too."""

    __tablename__ = "screen_people"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    show: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    show_work: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ScreenEvent(Base):
    """A pop-up for the TV: a PC locked (monitoring lock.requested), a P1 ticket raised, the website or the portal
    down or back up. `source` is unique, so the same alert from a push and from the catch-up job is one pop-up.
    Names and ticket titles are put in when a TV reads it, so a person hidden later is never named."""

    __tablename__ = "screen_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # pc_locked | p1 | site_down | site_up
    source: Mapped[str | None] = mapped_column(String(120), unique=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
