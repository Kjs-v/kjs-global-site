"""Meetings (online and offline), and the break type on monitoring events (a meeting is sent as one)

Revision ID: 0071
Revises: 0070
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0071"
down_revision: Union[str, None] = "0070"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "meetings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attendance_id", sa.Integer(), sa.ForeignKey("attendance.id", ondelete="CASCADE")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("end_source", sa.String(20), nullable=False, server_default=""),
        sa.Column("mom", sa.Text()),
        sa.Column("mom_at", sa.DateTime(timezone=True)),
        sa.Column("approval", sa.String(20), nullable=False, server_default=""),
        sa.Column("approval_asked_at", sa.DateTime(timezone=True)),
        sa.Column("decided_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decision_comment", sa.String(500)),
        sa.Column("lock_event_id", sa.BigInteger()),
        sa.Column("mom_reminded_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_meetings_user_id", "meetings", ["user_id"])
    op.create_index("ix_meetings_attendance_id", "meetings", ["attendance_id"])
    op.create_index("ix_meetings_started_at", "meetings", ["started_at"])
    op.create_index(
        "uq_meetings_one_open",
        "meetings",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_index(
        "uq_meetings_lock_event",
        "meetings",
        ["lock_event_id"],
        unique=True,
        postgresql_where=sa.text("lock_event_id IS NOT NULL"),
    )
    # The monitoring server reads a break of type "meeting" as a meeting (no tracking, no locks, productive)
    op.add_column("attendance_events", sa.Column("break_type", sa.String(20)))


def downgrade() -> None:
    op.drop_column("attendance_events", "break_type")
    op.drop_table("meetings")
