"""Notifications: copies for admins (Team activity), and indexes for the unread count and the clean-up

Revision ID: 0041
Revises: 0040
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0041"
down_revision: Union[str, None] = "0040"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "notifications", sa.Column("team_copy", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.create_index(
        "ix_notifications_unread",
        "notifications",
        ["user_id", "team_copy", "id"],
        postgresql_where=sa.text("read_at IS NULL"),
    )
    op.create_index(
        "ix_notifications_copies", "notifications", ["created_at"], postgresql_where=sa.text("team_copy")
    )


def downgrade() -> None:
    op.drop_index("ix_notifications_copies", "notifications")
    op.drop_index("ix_notifications_unread", "notifications")
    op.execute("DELETE FROM notifications WHERE team_copy")  # or they would look like the admin's own
    op.drop_column("notifications", "team_copy")
