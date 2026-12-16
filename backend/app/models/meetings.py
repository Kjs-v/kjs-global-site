from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

KINDS = ("online", "office", "outside")  # online, offline in the office, offline outside (a client visit)
APPROVALS = ("", "pending", "approved", "rejected")  # "" = not needed (yet)


class Meeting(Base, TimestampMixin):
    """A meeting while checked in (migration 0071). ended_at empty = in a meeting now. The laptop is not tracked
    and never locks; the monitoring server counts the time as productive. Minutes of meeting (MoM) are written
    when it ends; one ended by check-out (or made from an unlock) waits for them (mom empty)."""

    __tablename__ = "meetings"
    # At most one open meeting per person (a double tap or a second tab can't start two)
    __table_args__ = (
        Index("uq_meetings_one_open", "user_id", unique=True, postgresql_where=text("ended_at IS NULL")),
        Index(
            "uq_meetings_lock_event",
            "lock_event_id",
            unique=True,
            postgresql_where=text("lock_event_id IS NOT NULL"),
        ),
        Index("ix_meetings_started_at", "started_at"),
    )

    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    attendance_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("attendance.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))  # online | office | outside
    title: Mapped[str] = mapped_column(String(200))  # what about, or with whom
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_source: Mapped[str] = mapped_column(
        String(20), default="", server_default=""
    )  # button | check_out | auto | rejected | unlock
    mom: Mapped[str | None] = mapped_column(Text)  # minutes of meeting; empty = still to be written
    mom_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Past approval_after_minutes the manager approves it; rejected = the meeting ends at that mark.
    approval: Mapped[str] = mapped_column(String(20), default="", server_default="")
    approval_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_comment: Mapped[str | None] = mapped_column(String(500))
    # Made from a laptop lock approved as a meeting or client visit (the monitoring server's lock id)
    lock_event_id: Mapped[int | None] = mapped_column(BigInteger)
    mom_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
