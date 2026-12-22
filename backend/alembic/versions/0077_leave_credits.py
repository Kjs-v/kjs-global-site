"""Leave: what the credit runs need

Revision ID: 0077
Revises: 0076

- leave_ledger.period_end: the last day a run's credit pays for (the next run goes on from there).
- leave_balance_locks.credit_from: no credits for days before it (someone switched off and on again).
- leave_balance_locks.closed_until: the last cycle whose carry-over is done.
- leave_settings.last_run: how the last run went, for HR.
- Nothing is changed or removed. Down: the four columns go; the ledger's days stay.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0077"
down_revision: Union[str, None] = "0076"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("leave_ledger", sa.Column("period_end", sa.Date()))
    op.add_column("leave_balance_locks", sa.Column("credit_from", sa.Date()))
    op.add_column("leave_balance_locks", sa.Column("closed_until", sa.Date()))
    op.add_column("leave_settings", sa.Column("last_run", postgresql.JSONB()))


def downgrade() -> None:
    op.drop_column("leave_settings", "last_run")
    op.drop_column("leave_balance_locks", "closed_until")
    op.drop_column("leave_balance_locks", "credit_from")
    op.drop_column("leave_ledger", "period_end")
