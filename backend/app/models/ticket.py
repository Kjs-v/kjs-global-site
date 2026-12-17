"""Tickets (Leads & Tasks > Tasks & Track > Tickets): a request or problem anyone raises, works on and closes.

Status, severity, type and project hold the *key* of an item in the super admin's lists (ticket_settings). The
super admin may rename what a key shows as at any time; the key itself never changes, so old tickets stay right.
Every change (status, assignee, members, fields) is a TicketEvent with the reason the person gave.
One assignee at a time (or none): Ticket.assignee_id. Everyone linked to the ticket (past assignees, people added
by hand, and the assignee too) is a member: a TicketAssignee row (the table kept its old name).
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Ticket(Base, TimestampMixin):
    __tablename__ = "tickets"

    # Shown as <prefix><number> (KJS-581); the prefix is a setting, the number never changes (a database sequence)
    number: Mapped[int] = mapped_column(Integer, Identity(start=1), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(60), index=True)
    severity: Mapped[str] = mapped_column(String(60), index=True)
    kind: Mapped[str] = mapped_column(String(60))  # "Type" on screen
    project: Mapped[str] = mapped_column(String(60), index=True)
    sub_project: Mapped[str | None] = mapped_column(String(60))
    escalated: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    # The one person on it now (NULL: unassigned). Always also a member (a TicketAssignee row).
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id", ondelete="SET NULL"), index=True)
    source: Mapped[str] = mapped_column(
        String(20), default="portal", server_default="portal"
    )  # portal | report
    page_path: Mapped[str | None] = mapped_column(String(300))  # Report a problem: the page it was sent from
    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # resolved or closed
    # The resolution deadline counts from here (NULL: created_at). Moved on reopen or a stricter severity.
    sla_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # On hold since (a status that pauses the SLA): the resolution deadline moves on with the clock until it leaves.
    # NULL: not paused, or it was already late when it went on hold (a late ticket stays late).
    sla_paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Deleted by the super admin: hidden everywhere, kept in the database (nothing is lost, the audit row says who)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TicketAssignee(Base):
    """A ticket's MEMBERS: everyone linked to it (past assignees, people added by hand, and the assignee). None, one
    or many per ticket. The assignee itself is Ticket.assignee_id."""

    __tablename__ = "ticket_assignees"

    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    assigned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TicketComment(Base, TimestampMixin):
    __tablename__ = "ticket_comments"

    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text)
    edited: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TicketLink(Base):
    """One row per direction: A blocks B is stored on A as "blocks" and on B as "blocked_by"."""

    __tablename__ = "ticket_links"
    __table_args__ = (
        UniqueConstraint("ticket_id", "other_id", name="uq_ticket_links_pair"),
        CheckConstraint("ticket_id <> other_id", name="ck_ticket_links_not_self"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    other_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # blocks | blocked_by | relates
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TicketLinkMessage(Base):
    """The chat under a ticket's Links tab."""

    __tablename__ = "ticket_link_messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TicketEvent(Base):
    """The Activity tab: who changed what, from what to what, and why. actor_id empty = the system (auto-assign)."""

    __tablename__ = "ticket_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(
        String(40)
    )  # created, status, assignees, field, comment, file, link, ...
    detail: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TicketSettings(Base):
    """The super admin's settings (one row, id 1): words, lists, SLA hours, tabs, prefix, auto-assign, P1, Report a
    problem. `version` goes up on every save, so two super admins editing at once can't overwrite each other."""

    __tablename__ = "ticket_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class TicketCommentRead(Base):
    """How far each person has read a ticket's comments: the Comments tab badge counts only newer ones from others."""

    __tablename__ = "ticket_comment_reads"

    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # The newest comment id when they last opened the Comments tab (0 = nothing seen yet)
    last_comment_id: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
