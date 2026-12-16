"""Tickets: remember how far each person has read a ticket's comments (the Comments tab badge)

Revision ID: 0070
Revises: 0069

(First merged as a second 0066 next to 0066_screen_settings: two heads. Renumbered after 0069.)

- New table ticket_comment_reads: one row per person and ticket, with the newest comment id they had seen when
  they last opened the Comments tab. The badge counts only newer comments from other people.
- Every comment that exists now is marked seen for every person (MARK_OLD_SEEN): without it, a ticket read long
  ago would suddenly show all its old comments as new. Only comments written after the update count.
- Down: the table goes (the badge then has nothing to go by).
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0070"
down_revision: Union[str, None] = "0069"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Each person has seen every comment that exists now, on every ticket with comments (tested in
# tests/test_ticket_comment_reads.py)
MARK_OLD_SEEN = (
    "INSERT INTO ticket_comment_reads (ticket_id, user_id, last_comment_id) "
    "SELECT c.ticket_id, u.id, max(c.id) FROM ticket_comments c CROSS JOIN users u "
    "GROUP BY c.ticket_id, u.id ON CONFLICT (ticket_id, user_id) DO NOTHING"
)


def upgrade() -> None:
    # A database that ran this as the old 0066 (on the branch, before the renumbering) has the table already: only
    # the marking runs again (it skips rows that exist).
    if sa.inspect(op.get_bind()).has_table("ticket_comment_reads"):
        op.execute(MARK_OLD_SEEN)
        return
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
    op.execute(MARK_OLD_SEEN)


def downgrade() -> None:
    op.drop_index("ix_ticket_comment_reads_user_id", table_name="ticket_comment_reads")
    op.drop_table("ticket_comment_reads")
