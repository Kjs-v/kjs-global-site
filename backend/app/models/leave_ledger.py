"""Leave balances: the types, their policies (versions), the ledger, and the go-live date.

A balance is never stored: it is the sum of a person's ledger rows (services/leave/ledger.py). Ledger rows are never
changed or deleted (a trigger refuses it, migration 0074): a mistake is put right with a new row."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class LeaveType(Base, TimestampMixin):
    """casual, sick, ... A used type is archived, never deleted: old requests keep its code."""

    __tablename__ = "leave_types"

    code: Mapped[str] = mapped_column(
        String(30), unique=True
    )  # as in leave_requests.leave_type; never changes
    name: Mapped[str] = mapped_column(String(60))
    paid: Mapped[bool] = mapped_column(Boolean, default=True)  # unpaid: no balance, no policy
    half_day: Mapped[bool] = mapped_column(Boolean, default=True)
    needs_document: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    # Who may use it: these departments (users.branch; empty = all), after this many months of service
    departments: Mapped[list[str]] = mapped_column(JSONB, default=list)
    min_service_months: Mapped[int] = mapped_column(Integer, default=0)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class LeavePolicy(Base, TimestampMixin):
    """One version of a type's rules, from a date on. The newest version whose date has come applies; an older one is
    never changed, so days already given stay as they were."""

    __tablename__ = "leave_policies"
    __table_args__ = (
        UniqueConstraint("leave_type_id", "effective_from", name="uq_leave_policies_type_from"),
        CheckConstraint("entitlement >= 0", name="ck_leave_policies_entitlement"),
    )

    leave_type_id: Mapped[int] = mapped_column(ForeignKey("leave_types.id"))
    effective_from: Mapped[date] = mapped_column(Date)
    entitlement: Mapped[Decimal] = mapped_column(Numeric(6, 2))  # days per 12-month cycle
    cycle_start_month: Mapped[int] = mapped_column(
        Integer
    )  # 1 = calendar year, 4 = financial year, else custom
    credit_every: Mapped[str] = mapped_column(
        String(12)
    )  # monthly | quarterly | half_yearly | yearly | custom | days
    every_days: Mapped[int | None] = mapped_column(Integer)  # "days" only: credit_days for every so many days
    credit_days: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    credit_months: Mapped[list[int]] = mapped_column(
        JSONB, default=list
    )  # custom only: the cycle's months (1-12)
    timing: Mapped[str] = mapped_column(
        String(10)
    )  # upfront (first day of the period) | accrued (its last day)
    prorate: Mapped[bool] = mapped_column(Boolean, default=True)  # someone who joins mid-cycle gets a share
    # At the cycle's end: carry | expire | encash | mix (carry up to carry_limit, encash up to encash_limit, the rest ends)
    unused: Mapped[str] = mapped_column(String(10))
    carry_limit: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))  # carry, mix; NULL = no limit
    encash_limit: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))  # encash, mix; NULL = no limit
    # Days that end may pay an advance taken for the next cycle (False: LeaveLedger.own_year on each credit)
    pay_next_year: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    carry_expires_months: Mapped[int | None] = mapped_column(Integer)  # carried days end then; NULL = never
    allow_advance: Mapped[bool] = mapped_column(Boolean, default=False)  # HR may let the balance go below 0
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    @property
    def carries(self) -> bool:
        return self.unused in ("carry", "mix")


class LeaveLedger(Base):
    """Append-only. days: + gives, - takes. credit_id: the credit row a debit took its days from (NULL on a credit, and
    on an advance, which later credits fill up)."""

    __tablename__ = "leave_ledger"
    __table_args__ = (
        CheckConstraint("days <> 0", name="ck_leave_ledger_days"),
        Index("ix_leave_ledger_user_type", "user_id", "leave_type_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    leave_type_id: Mapped[int] = mapped_column(ForeignKey("leave_types.id"))
    kind: Mapped[str] = mapped_column(String(20))
    days: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    effective_on: Mapped[date] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)  # the last day a credit can be used
    period_end: Mapped[date | None] = mapped_column(Date)  # a run's credit: the last day it pays for
    # A credit that never pays an advance for leave after its last day
    own_year: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    credit_id: Mapped[int | None] = mapped_column(ForeignKey("leave_ledger.id"), index=True)
    request_id: Mapped[int | None] = mapped_column(ForeignKey("leave_requests.id"), index=True)
    reason: Mapped[str] = mapped_column(String(300), default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # NULL = a job
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    idempotency_key: Mapped[str] = mapped_column(
        String(120), unique=True
    )  # the same thing is never saved twice


class LeaveBalanceLock(Base):
    """One row per person and type, only to lock (SELECT ... FOR UPDATE) before a balance is read and used."""

    __tablename__ = "leave_balance_locks"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    leave_type_id: Mapped[int] = mapped_column(
        ForeignKey("leave_types.id", ondelete="CASCADE"), primary_key=True
    )
    credit_from: Mapped[date | None] = mapped_column(Date)  # no credits for days before it (was switched off)
    closed_until: Mapped[date | None] = mapped_column(
        Date
    )  # the last cycle whose carry-over is done ended then


class LeaveSettings(Base):
    """One row (id 1). go_live: balances start here, everyone at 0; nothing before it ever touches the ledger."""

    __tablename__ = "leave_settings"
    __table_args__ = (CheckConstraint("id = 1", name="ck_leave_settings_one_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    go_live: Mapped[date | None] = mapped_column(Date)
    last_run: Mapped[dict | None] = mapped_column(JSONB)  # how the last credit run went (leave/credits.py)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
