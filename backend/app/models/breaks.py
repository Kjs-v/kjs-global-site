from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Break(Base, TimestampMixin):
    """A break taken while checked in (migrations 0039, 0040). ended_at empty = on a break now. Work hours don't change."""

    __tablename__ = "breaks"
    # At most one open break per person: a double tap or a second tab can't start two
    __table_args__ = (
        Index("uq_breaks_one_open", "user_id", unique=True, postgresql_where=text("ended_at IS NULL")),
    )

    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    attendance_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("attendance.id", ondelete="CASCADE"), index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_source: Mapped[str] = mapped_column(
        String(20), default="", server_default=""
    )  # button | check_out | auto
    reminded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )  # told once, like the next one
    manager_told_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
