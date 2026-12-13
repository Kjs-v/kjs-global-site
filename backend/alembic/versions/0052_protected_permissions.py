"""Protected permissions (plan F): the list the super admin edits

Revision ID: 0052
Revises: 0051

Starts with jobs.manage, leads.assign and leads.download (frozen copy). permissions.give_protected and roles.manage
are always protected in code. Nobody gets the new keys (leads.assign, leads.download, permissions.give_protected)
until they are given: the Admin role's stored list is not touched; the Super admin role picks them up by itself.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0052"
down_revision: Union[str, None] = "0051"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

START = ("jobs.manage", "leads.assign", "leads.download")


def upgrade() -> None:
    table = op.create_table(
        "protected_permissions",
        sa.Column("key", sa.String(60), primary_key=True),
        sa.Column("added_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.bulk_insert(table, [{"key": k} for k in START])


def downgrade() -> None:
    op.drop_table("protected_permissions")
