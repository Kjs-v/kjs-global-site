"""Job settings changed in the portal: config_overrides

Revision ID: 0051
Revises: 0050

Order: default < ini file < portal (this table) < KJS__ env. Empty at first: everything stays as the ini files say.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0051"
down_revision: Union[str, None] = "0050"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "config_overrides",
        sa.Column("section", sa.String(40), primary_key=True),
        sa.Column("key", sa.String(60), primary_key=True),
        sa.Column("value", sa.String(200), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("config_overrides")
