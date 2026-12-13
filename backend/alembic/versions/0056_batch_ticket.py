"""Every batch is a ticket (plan D)

Revision ID: 0056
Revises: 0055

batches.ticket_id: the work ticket raised when the batch was given out (Tasks & Track is the ticket list). It is
closed by itself when the batch is finished (every record worked) or taken back. NULL for batches before this, or
when the super admin's ticket lists were empty.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0056"
down_revision: Union[str, None] = "0055"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "batches",
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("batches", "ticket_id")
