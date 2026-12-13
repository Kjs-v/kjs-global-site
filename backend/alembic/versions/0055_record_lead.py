"""A record made into a lead (plan C step 2)

Revision ID: 0055
Revises: 0054

buyer_records.lead_id: the lead "Make a lead" created from it, so it is never made twice.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0055"
down_revision: Union[str, None] = "0054"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "buyer_records",
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("buyer_records", "lead_id")
