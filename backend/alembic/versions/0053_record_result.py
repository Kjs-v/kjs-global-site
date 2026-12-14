"""Imported records get a result from the shared outcome list (plan C)

Revision ID: 0053
Revises: 0052

buyer_records.result: one of app/core/outcomes.py KEYS (quote_sent, spam, wrong_number...), empty = none yet. The
free-text `outcome` stays as the person's note. A waste result (spam, wrong number, not interested, duplicate) is
never sent to anyone again.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0053"
down_revision: Union[str, None] = "0052"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("buyer_records", sa.Column("result", sa.String(40), nullable=False, server_default=""))
    # "No reply" tries: after assign.ini no_reply_tries the record is closed as no reply
    op.add_column(
        "buyer_records", sa.Column("no_reply_count", sa.Integer(), nullable=False, server_default="0")
    )
    # Calls in a batch nobody answered: the record left for someone else, the call still counts for this batch
    op.add_column("batches", sa.Column("no_replies", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("batches", "no_replies")
    op.drop_column("buyer_records", "no_reply_count")
    op.drop_column("buyer_records", "result")
