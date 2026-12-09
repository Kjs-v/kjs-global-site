"""Breaks: when the person was reminded, and when their manager was told (each once per break)

Revision ID: 0040
Revises: 0039
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0040"
down_revision: Union[str, None] = "0039"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("breaks", sa.Column("reminded_at", sa.DateTime(timezone=True)))
    op.add_column("breaks", sa.Column("manager_told_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("breaks", "manager_told_at")
    op.drop_column("breaks", "reminded_at")
