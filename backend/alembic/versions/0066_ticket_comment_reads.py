"""Tickets: remember how far each person has read a ticket's comments (the Comments tab badge)

Revision ID: 0066
Revises: 0065

- New table ticket_comment_reads: one row per person and ticket, with the newest comment id they had seen when
  they last opened the Comments tab. The badge counts only newer comments from other people.
- No rows to start with: every comment that exists now counts as new once (then opening the tab clears it).
- Down: the table goes (the badge then has nothing to go by).
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0066"
down_revision: Union[str, None] = "0065"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ticket_comment_reads",
        sa.Column(
            "ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("last_comment_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_ticket_comment_reads_user_id", "ticket_comment_reads", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_ticket_comment_reads_user_id", table_name="ticket_comment_reads")
    op.drop_table("ticket_comment_reads")
