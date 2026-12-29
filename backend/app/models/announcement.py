"""Announcements to all staff (migration 0084): the message, and one row per person it went to."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Announcement(Base, TimestampMixin):
    """created_at = when it was sent. It is never changed after that."""

    __tablename__ = "announcements"

    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(
        String(20)
    )  # read (opening it is enough) | ack (an "I have read this" button)
    email: Mapped[bool] = mapped_column(Boolean)
    sent_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    # Made by the page for one message: a second click or a retry with the same key never sends it twice
    send_key: Mapped[str] = mapped_column(String(64), unique=True)


class AnnouncementPerson(Base):
    """Someone it was sent to: only people who were active then (new joiners don't get old ones)."""

    __tablename__ = "announcement_people"

    announcement_id: Mapped[int] = mapped_column(
        ForeignKey("announcements.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
