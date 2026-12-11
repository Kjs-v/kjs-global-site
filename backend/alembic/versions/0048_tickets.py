"""Tickets (Leads & Tasks > Tasks & Track > Tickets): the tickets, their assignees, comments, links, link chat,
activity, and the super admin's settings

Revision ID: 0048
Revises: 0047

- tickets.number is an identity column: shown as <prefix><number> (KJS-581), never reused, never changed.
- The new permission tickets.manage (settings page, deleting tickets) is not given to any role here: the locked
  Super admin role picks up every new permission at its next login (role_service.sync_locked_role). The Admin role
  must NOT get it (only the super admin changes the ticket settings).
- ticket_settings starts empty: the service fills in the starting values the first time it is read.
- Everyone logged in may see and work on tickets: no permission to hand out.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0048"
down_revision: Union[str, None] = "0047"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _user(name: str, ondelete: str = "SET NULL") -> sa.Column:
    return sa.Column(name, sa.Integer(), sa.ForeignKey("users.id", ondelete=ondelete))


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "tickets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("number", sa.Integer(), sa.Identity(start=1), nullable=False, unique=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(60), nullable=False),
        sa.Column("severity", sa.String(60), nullable=False),
        sa.Column("kind", sa.String(60), nullable=False),
        sa.Column("project", sa.String(60), nullable=False),
        sa.Column("sub_project", sa.String(60)),
        sa.Column("escalated", sa.Boolean(), nullable=False, server_default=sa.false()),
        _user("created_by"),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="SET NULL")),
        sa.Column("source", sa.String(20), nullable=False, server_default="portal"),
        sa.Column("page_path", sa.String(300)),
        sa.Column("first_response_at", sa.DateTime(timezone=True)),
        sa.Column("done_at", sa.DateTime(timezone=True)),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        _now("created_at"),
        _now("updated_at"),
    )
    for col in ("status", "severity", "project", "created_by", "parent_id"):
        op.create_index(f"ix_tickets_{col}", "tickets", [col])

    op.create_table(
        "ticket_assignees",
        sa.Column(
            "ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        _user("assigned_by"),
        _now("assigned_at"),
    )
    op.create_index("ix_ticket_assignees_user_id", "ticket_assignees", ["user_id"])

    op.create_table(
        "ticket_comments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        _user("author_id"),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("edited", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        _now("created_at"),
        _now("updated_at"),
    )
    op.create_index("ix_ticket_comments_ticket_id", "ticket_comments", ["ticket_id"])

    op.create_table(
        "ticket_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("other_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        _user("created_by"),
        _now("created_at"),
        sa.UniqueConstraint("ticket_id", "other_id", name="uq_ticket_links_pair"),
        sa.CheckConstraint("ticket_id <> other_id", name="ck_ticket_links_not_self"),
    )
    op.create_index("ix_ticket_links_ticket_id", "ticket_links", ["ticket_id"])
    op.create_index("ix_ticket_links_other_id", "ticket_links", ["other_id"])

    op.create_table(
        "ticket_link_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        _user("author_id"),
        sa.Column("body", sa.Text(), nullable=False),
        _now("created_at"),
    )
    op.create_index("ix_ticket_link_messages_ticket_id", "ticket_link_messages", ["ticket_id"])

    op.create_table(
        "ticket_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        _user("actor_id"),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("detail", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("reason", sa.Text()),
        _now("created_at"),
    )
    op.create_index("ix_ticket_events_ticket_id", "ticket_events", ["ticket_id"])

    op.create_table(
        "ticket_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        _user("updated_by"),
        _now("updated_at"),
    )


def downgrade() -> None:
    for t in (
        "ticket_settings",
        "ticket_events",
        "ticket_link_messages",
        "ticket_links",
        "ticket_comments",
        "ticket_assignees",
        "tickets",
    ):
        op.drop_table(t)
    # The permission leaves every role and person (the older code has no such key)
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "UPDATE roles SET permissions = permissions - 'tickets.manage', version = version + 1 "
            "WHERE permissions ? 'tickets.manage'"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE users SET role_permissions = role_permissions - 'tickets.manage', "
            "permissions = permissions - 'tickets.manage' "
            "WHERE role_permissions ? 'tickets.manage' OR permissions ? 'tickets.manage'"
        )
    )
