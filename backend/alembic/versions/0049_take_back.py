"""Auto-assign take-back: records with no outcome after N working days go back to the pool

Revision ID: 0049
Revises: 0047 (0048 is taken by the open tickets PR #46: whichever merges second points down_revision at the other)

- buyer_records.assigned_at: when the record was given to its current batch. Records already assigned get the
  deploy time (not their batch's age): else the first run after deploy would take back every old batch at once,
  with no warning first.
- buyer_records.returned_at / returned_from: when (and from whom) it last came back. Auto-assign gives fresh
  records first (returned_at empty), and never gives a record back to the person it was taken from.
- batches.warned_on: the day its person was last told "these will be taken back tomorrow" (one bell a day).
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0049"
down_revision: Union[str, None] = "0047"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("buyer_records", sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("buyer_records", sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "buyer_records", sa.Column("returned_from", sa.Integer(), sa.ForeignKey("users.id"), nullable=True)
    )
    op.add_column("batches", sa.Column("warned_on", sa.Date(), nullable=True))
    op.execute(
        "UPDATE buyer_records SET assigned_at = now() WHERE batch_id IS NOT NULL AND status = 'assigned'"
    )


def downgrade() -> None:
    op.drop_column("batches", "warned_on")
    op.drop_column("buyer_records", "returned_from")
    op.drop_column("buyer_records", "returned_at")
    op.drop_column("buyer_records", "assigned_at")
