"""Announcements to all staff, and who has read them

Revision ID: 0084
Revises: 0083

The new permission announcements.send is given to no role here: the locked Super admin role picks it up at its next
login (role_service.sync_locked_role). It starts on the protected list, so only the super admin (or a trusted admin
who has it) gives it to others.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0084"
down_revision: Union[str, None] = "0083"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("email", sa.Boolean(), nullable=False),
        sa.Column("sent_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("send_key", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_announcements_sent_by", "announcements", ["sent_by"])
    op.create_table(
        "announcement_people",
        sa.Column(
            "announcement_id",
            sa.Integer(),
            sa.ForeignKey("announcements.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.Column("acked_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_announcement_people_user_id", "announcement_people", ["user_id"])
    op.execute(
        "INSERT INTO protected_permissions (key) VALUES ('announcements.send') ON CONFLICT (key) DO NOTHING"
    )


def downgrade() -> None:
    op.execute("DELETE FROM protected_permissions WHERE key = 'announcements.send'")
    op.drop_table("announcement_people")
    op.drop_table("announcements")
