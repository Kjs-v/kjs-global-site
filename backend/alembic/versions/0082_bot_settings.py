"""KJS Bot: the super admin's settings (Super admin > Manage KJS Bot)

Revision ID: 0082
Revises: 0081

- bot_settings: one row (id 1): the AI on or paused, extra instructions, the daily limits. Empty = the starting values.
- The new permission bot.manage is not given to any role here: the locked Super admin role picks up every new
  permission at its next login (role_service.sync_locked_role). The Admin role must NOT get it.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0082"
down_revision: Union[str, None] = "0081"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bot_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("bot_settings")
