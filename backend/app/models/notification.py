from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Notification(Base, TimestampMixin):
    """In-app message for one person (the bell in the header). The email copy is sent
    later by the `send_emails` job, so a slow mail server never slows a request."""

    __tablename__ = "notifications"
    __table_args__ = (  # migration 0041: the 30-second unread count, and deleting old copies
        Index(
            "ix_notifications_unread", "user_id", "team_copy", "id", postgresql_where=text("read_at IS NULL")
        ),
        Index("ix_notifications_copies", "created_at", postgresql_where=text("team_copy")),
        Index("ix_notifications_bot_pending", "id", postgresql_where=text("bot_copied_at IS NULL")),  # 0065
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40))  # lead.assigned, board.alert, … (old rows: lead.sla_breach)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(255), default="")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_status: Mapped[str] = mapped_column(
        String(20), default="pending", index=True
    )  # pending | sending | sent | skipped | failed
    # An admin's copy of someone else's notification (the bell's Team activity): no email, no pop-up
    team_copy: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    email_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # When the KJS Bot job looked at it (copied into the bot chat, or left out). NULL = not yet (migration 0065).
    bot_copied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
