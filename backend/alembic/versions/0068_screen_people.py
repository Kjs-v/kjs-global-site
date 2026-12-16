"""Office TV screen: who shows in the "Working on now" list

Revision ID: 0068
Revises: 0067

- screen_people: one row per person the super admin changed in Manage dashboard > People (show, show what they
  work on). No row = shown with their work, so a new person appears by default. Deleted with the person.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0068"
down_revision: Union[str, None] = "0067"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "screen_people",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("show", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("show_work", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("screen_people")
