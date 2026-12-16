"""Office TV screen: pop-ups (a PC locked, a P1 ticket, the website or the portal down)

Revision ID: 0069
Revises: 0068

- screen_events: one row per pop-up. source is unique (the same monitoring alert from a push and from the
  catch-up job is one pop-up). Rows older than a week are deleted by the screen_site_check job.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0069"
down_revision: Union[str, None] = "0068"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "screen_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("source", sa.String(120), unique=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("data", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_screen_events_created_at", "screen_events", ["created_at"])


def downgrade() -> None:
    op.drop_table("screen_events")
