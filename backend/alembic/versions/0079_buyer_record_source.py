"""Buyer records: where each one came from, and the lead agent's own id for it

Revision ID: 0079
Revises: 0078

- New column buyer_records.source: "import" (an Excel / CSV file, every existing row) or "lead_agent" (sent by the
  KJS lead platform through POST /api/v1/integrations/lead-agent/records, backlog R146).
- New column buyer_records.external_key: the lead platform's id for the company (for example "la:1842"); NULL for
  imported rows. Unique, so the same lead sent twice is saved once.
- Down: both columns go (the records themselves stay).

Follows 0078 (leave policy options), the last one on main on 22 Dec. Before merging, check no other merged PR took
0079 too (two heads): if one did, renumber this one after it.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0079"
down_revision: Union[str, None] = "0078"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "buyer_records",
        sa.Column("source", sa.String(20), nullable=False, server_default="import"),
    )
    op.add_column("buyer_records", sa.Column("external_key", sa.String(60), nullable=True))
    op.create_index("ix_buyer_records_source", "buyer_records", ["source"])
    op.create_unique_constraint("uq_buyer_records_external_key", "buyer_records", ["external_key"])


def downgrade() -> None:
    op.drop_constraint("uq_buyer_records_external_key", "buyer_records", type_="unique")
    op.drop_index("ix_buyer_records_source", table_name="buyer_records")
    op.drop_column("buyer_records", "external_key")
    op.drop_column("buyer_records", "source")
