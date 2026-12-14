"""KJS Bot: every notification is also posted in each person's own bot chat

Revision ID: 0065
Revises: 0064

- chat_channels.kind may be 'bot' (one per person: dm_key "bot:<user id>", that person the only member).
- chat_messages.sender_id may be NULL (= KJS Bot), and a new JSONB column meta holds a bot message's link,
  notification kind and id (and later its buttons).
- notifications.bot_copied_at: when the bot job looked at it (copied, or left out). Every notification that
  exists now is marked as looked at: only new ones reach the bot (decided 14 Dec). A partial index keeps the job's
  "not yet" lookup small.
- Down: bot chats and their messages are deleted (they are only copies of notifications), then the columns go and
  the old kind rule comes back.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0065"
down_revision: Union[str, None] = "0064"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_chat_channels_kind", "chat_channels", type_="check")
    op.create_check_constraint(
        "ck_chat_channels_kind", "chat_channels", "kind IN ('channel', 'group', 'dm', 'bot')"
    )
    op.alter_column("chat_messages", "sender_id", existing_type=sa.Integer(), nullable=True)
    op.add_column("chat_messages", sa.Column("meta", postgresql.JSONB(), nullable=True))
    op.add_column("notifications", sa.Column("bot_copied_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE notifications SET bot_copied_at = now()")
    op.create_index(
        "ix_notifications_bot_pending",
        "notifications",
        ["id"],
        postgresql_where=sa.text("bot_copied_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_notifications_bot_pending", table_name="notifications")
    op.drop_column("notifications", "bot_copied_at")
    op.execute(
        "DELETE FROM chat_channels WHERE kind = 'bot'"
    )  # their messages and members go with them (CASCADE)
    op.execute("DELETE FROM chat_messages WHERE sender_id IS NULL")
    op.drop_column("chat_messages", "meta")
    op.alter_column("chat_messages", "sender_id", existing_type=sa.Integer(), nullable=False)
    op.drop_constraint("ck_chat_channels_kind", "chat_channels", type_="check")
    op.create_check_constraint("ck_chat_channels_kind", "chat_channels", "kind IN ('channel', 'group', 'dm')")
