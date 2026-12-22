from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class LeaveRequest(Base, TimestampMixin):
    """Leave asked for by an employee, approved in two steps: their manager, then HR (services/leave/approval.py).
    status stays "pending" through both steps; "approved" always means HR's final yes."""

    __tablename__ = "leave_requests"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    leave_type: Mapped[str] = mapped_column(String(30))  # casual | sick | earned | unpaid
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date, index=True)
    is_half_day: Mapped[bool] = mapped_column(Boolean, default=False)
    half_day_session: Mapped[str | None] = mapped_column(String(20))  # first_half | second_half
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(
        String(20), default="pending", index=True
    )  # pending | approved | rejected | cancelled
    # manager | hr: the step it waits at, or was decided at (rejected + manager = the manager said no)
    stage: Mapped[str] = mapped_column(String(10), default="manager", server_default="manager")
    # Who does the manager step, when HR gave it to someone else. NULL = the employee's manager as of now
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # True: asked for once balances had started, so its days are in leave_days and the ledger (leave/usage.py)
    counted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # New dates for this approved leave: it stays until this request is approved
    replaces_id: Mapped[int | None] = mapped_column(
        ForeignKey("leave_requests.id", ondelete="SET NULL"), index=True
    )
    cancel_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # approved: HR decides
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(255))


class LeaveApproval(Base):
    """What happened at each step of a request, in order. Rows are only added."""

    __tablename__ = "leave_approvals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("leave_requests.id", ondelete="CASCADE"), index=True)
    step: Mapped[str] = mapped_column(String(10))  # manager | hr | cancel
    decision: Mapped[str] = mapped_column(String(12))  # approved | rejected | skipped | reassigned | …
    by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))  # NULL = skipped
    to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))  # reassigned to
    comment: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LeaveDay(Base):
    """One day of a counted request (or part of it) and how it is paid for."""

    __tablename__ = "leave_days"
    __table_args__ = (UniqueConstraint("request_id", "day", "how", name="uq_leave_days_request_day_how"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("leave_requests.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date, index=True)
    days: Mapped[Decimal] = mapped_column(Numeric(3, 2))  # 1, 0.5, or the part of it paid for this way
    how: Mapped[str] = mapped_column(String(10))  # paid | unpaid | advance | short (HR has not split it yet)
