"""Call back on a date (plan C step 2)

Revision ID: 0054
Revises: 0053

A record marked "call back" gets status call_back and a date. It stays with its person (and its batch, which no
longer waits for it); on that date the person gets a bell. call_back_rang_on = the day that bell was sent (or the
last note after it: the take-back clock counts from there); call_back_warned_on = the last "taken back tomorrow" bell.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0054"
down_revision: Union[str, None] = "0053"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("buyer_records", sa.Column("call_back_on", sa.Date(), nullable=True))
    op.add_column("buyer_records", sa.Column("call_back_rang_on", sa.Date(), nullable=True))
    op.add_column("buyer_records", sa.Column("call_back_warned_on", sa.Date(), nullable=True))
    op.create_index("ix_buyer_records_call_back_on", "buyer_records", ["call_back_on"])


def downgrade() -> None:
    op.drop_index("ix_buyer_records_call_back_on", table_name="buyer_records")
    op.drop_column("buyer_records", "call_back_warned_on")
    op.drop_column("buyer_records", "call_back_rang_on")
    op.drop_column("buyer_records", "call_back_on")
