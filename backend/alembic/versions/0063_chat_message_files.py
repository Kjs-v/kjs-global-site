"""KJS Chat: files on messages (chat_messages.file_ids)

Revision ID: 0063
Revises: 0062

- file_ids: the files (table files, owner "chat", owner id = the chat's id) sent with a message, in order.
  Empty for every existing message. A message may now have no text when it has files.
- Down: the column goes; the files stay in storage and in the files table (owner chat), only unlinked.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0063"
down_revision: Union[str, None] = "0062"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("file_ids", JSONB(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("chat_messages", "file_ids")
