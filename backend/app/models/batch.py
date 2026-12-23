from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class RecordList(Base, TimestampMixin):
    """One imported file of buyer records (Excel/CSV)."""

    __tablename__ = "record_lists"

    name: Mapped[str] = mapped_column(String(200))
    rows: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class BuyerRecord(Base, TimestampMixin):
    """One company/contact to work on (call, email, qualify). Auto-assign puts records into batches."""

    __tablename__ = "buyer_records"
    # Auto-assign picks "new records of this category, oldest first" (migration 0010)
    __table_args__ = (Index("ix_buyer_records_pick", "status", "category", "id"),)

    list_id: Mapped[int] = mapped_column(ForeignKey("record_lists.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(60), index=True)  # category slug, e.g. coffee
    company: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str] = mapped_column(String(120), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    country: Mapped[str] = mapped_column(String(80), default="")
    website: Mapped[str] = mapped_column(String(255), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(
        String(20), default="new", index=True
    )  # new | assigned | done | skipped | call_back
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id"), index=True)
    outcome: Mapped[str] = mapped_column(String(300), default="")  # the person's note (free text)
    # One of app/core/outcomes.py (plan C); "" = none yet. A waste one is never sent to anyone again
    result: Mapped[str] = mapped_column(String(40), default="", server_default="")
    no_reply_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )  # tries nobody answered
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Take-back (assign.ini take_back_days): when it was given to its current batch, and when / from whom it last
    # came back with no outcome. Fresh records (returned_at empty) are given out first.
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    returned_from: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # Call back (status call_back): the day to call again; it stays with its batch's person, who gets a bell that
    # day (call_back_rang_on = the day the bell went)
    call_back_on: Mapped[date | None] = mapped_column(Date, index=True)
    call_back_rang_on: Mapped[date | None] = mapped_column(
        Date
    )  # or the last note after it (the clock's start)
    call_back_warned_on: Mapped[date | None] = mapped_column(Date)  # last "taken back tomorrow" bell
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"))  # "Make a lead"
    # Where it came from (migration 0075): "import" (Excel / CSV) or "lead_agent" (the KJS lead platform, R146)
    source: Mapped[str] = mapped_column(String(20), default="import", server_default="import", index=True)
    # The lead platform's id for the company ("la:1842"); unique, so a lead sent twice is saved once
    external_key: Mapped[str | None] = mapped_column(String(60), unique=True)


class Batch(Base, TimestampMixin):
    """A set of records given to one person on one day."""

    __tablename__ = "batches"
    __table_args__ = (
        Index(
            "uq_batches_one_open_per_user", "user_id", unique=True, postgresql_where=text("status = 'open'")
        ),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)  # IST date
    size: Mapped[int] = mapped_column(Integer)
    # open | done | returned (owner disabled, or records taken back after take_back_days with no outcome)
    status: Mapped[str] = mapped_column(String(20), default="open")
    warned_on: Mapped[date | None] = mapped_column(Date)  # last "taken back tomorrow" bell (one a day)
    ticket_id: Mapped[int | None] = mapped_column(
        ForeignKey("tickets.id", ondelete="SET NULL")
    )  # its work ticket
    no_replies: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )  # calls nobody answered (left it)
