"""KJS Chat: emoji reactions on messages (chat_reactions)

Revision ID: 0062
Revises: 0061

- One row per person per emoji per message (unique), so adding the same emoji twice does nothing.
- Deleting a message row (never done today: messages are soft-deleted) or a person removes their reactions.
- Down: the table goes; the code before this change never reads it.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0062"
down_revision: Union[str, None] = "0061"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "chat_reactions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "message_id", sa.Integer(), sa.ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("emoji", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("message_id", "user_id", "emoji", name="uq_chat_reactions_message_user_emoji"),
    )
    op.create_index("ix_chat_reactions_message_id", "chat_reactions", ["message_id"])


def downgrade() -> None:
    op.drop_index("ix_chat_reactions_message_id", table_name="chat_reactions")
    op.drop_table("chat_reactions")
