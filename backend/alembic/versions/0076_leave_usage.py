"""Leave: the days of a request and how they are paid for, new dates, cancelling approved leave

Revision ID: 0076
Revises: 0075

- leave_requests.counted (false for every request so far: asked for before balances start, they never touch them),
  replaces_id, cancel_asked_at.
- leave_days: one row per day of a counted request (paid | unpaid | advance | short).
- Nothing is changed or removed. Down: the columns and leave_days go; requests and the ledger stay.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0076"
down_revision: Union[str, None] = "0075"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "leave_requests", sa.Column("counted", sa.Boolean(), nullable=False, server_default="false")
    )
    op.add_column(
        "leave_requests",
        sa.Column("replaces_id", sa.Integer(), sa.ForeignKey("leave_requests.id", ondelete="SET NULL")),
    )
    op.create_index("ix_leave_requests_replaces_id", "leave_requests", ["replaces_id"])
    op.add_column("leave_requests", sa.Column("cancel_asked_at", sa.DateTime(timezone=True)))
    op.create_table(
        "leave_days",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "request_id",
            sa.Integer(),
            sa.ForeignKey("leave_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("days", sa.Numeric(3, 2), nullable=False),
        sa.Column("how", sa.String(10), nullable=False),
        sa.UniqueConstraint("request_id", "day", "how", name="uq_leave_days_request_day_how"),
    )
    op.create_index("ix_leave_days_day", "leave_days", ["day"])


def downgrade() -> None:
    op.drop_table("leave_days")
    op.drop_column("leave_requests", "cancel_asked_at")
    op.drop_index("ix_leave_requests_replaces_id", "leave_requests")
    op.drop_column("leave_requests", "replaces_id")
    op.drop_column("leave_requests", "counted")
