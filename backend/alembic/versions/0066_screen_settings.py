"""Office TV screen: the super admin's settings (Super admin > Manage dashboard)

Revision ID: 0066
Revises: 0065

- screen_settings: one row (id 1) with what the TV shows: pages, rotation, pop-ups, the "Working on now" panel and the
  sales targets. It starts empty: the service fills in the starting values the first time it is read.
- The new permission screen.manage is not given to any role here: the locked Super admin role picks up every new
  permission at its next login (role_service.sync_locked_role). The Admin role must NOT get it.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0066"
down_revision: Union[str, None] = "0065"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "screen_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("screen_settings")
