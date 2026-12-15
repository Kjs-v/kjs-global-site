"""Reminders: remember which reminder each person already got (sent_once)

Revision ID: 0064
Revises: 0063

- New table sent_once (user_id, key, created_at), unique (user_id, key): "punch_in:2026-12-14",
  "punch_out:2026-12-14", "ticket_due:<ticket id>:<deadline>". The reminder jobs insert a row and send only when
  the insert went through, so a reminder goes once even if two job runs overlap.
- Down: the table goes (reminders already sent could be sent again once).
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0064"
down_revision: Union[str, None] = "0063"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sent_once",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "key", name="uq_sent_once_user_key"),
    )
    op.create_index("ix_sent_once_created_at", "sent_once", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_sent_once_created_at", table_name="sent_once")
    op.drop_table("sent_once")
