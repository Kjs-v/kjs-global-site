from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SentOnce(Base):
    """A reminder already sent to this person (migration 0064). `key` names what it was about, e.g.
    "punch_in:2026-12-14" or "ticket_due:55:<deadline>". The unique pair makes sending once safe even if two
    job runs overlap. Old rows are deleted after reminders.ini keep_days."""

    __tablename__ = "sent_once"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_sent_once_user_key"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
