"""tickets: sla_from, the moment the resolution deadline counts from

Revision ID: 0048a
Revises: 0048
Create Date: 2026-12-11

Named 0048a, not 0049: open PR #49 already takes 0049 (see backend/CLAUDE.md item 3).

NULL means created_at. Set again when a ticket is reopened or moved to a stricter severity, so the list ("breached")
and the escalation job always use the same deadline.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0048a"
down_revision: Union[str, None] = "0048"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("sla_from", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("tickets", "sla_from")
