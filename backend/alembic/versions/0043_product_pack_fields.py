"""Products: blends, bulk sizes, pack kinds (lists of short words) for the new website's product page

Revision ID: 0043
Revises: 0042
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0043"
down_revision: Union[str, None] = "0042"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FIELDS = ("blends", "bulk_sizes", "pack_kinds")


def upgrade() -> None:
    # Empty for every product today; filled in Admin > Products. No guessing from pack_formats (free text).
    for name in FIELDS:
        op.add_column(
            "products", sa.Column(name, JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb"))
        )


def downgrade() -> None:
    for name in reversed(FIELDS):
        op.drop_column("products", name)
