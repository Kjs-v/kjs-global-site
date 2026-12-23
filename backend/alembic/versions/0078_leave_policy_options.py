"""Leave policies: days every N days, a limit on encashing, a mix at the year's end

Revision ID: 0078
Revises: 0077

- leave_policies.every_days, credit_days: credit_every "days" = credit_days for every so many calendar days.
- leave_policies.encash_limit: unused "encash" or "mix" (carry on, then encash, the rest ends). NULL = no limit.
- leave_policies.pay_next_year: may days that end pay an advance taken for the next leave year. True = as before.
- leave_ledger.own_year: this credit may not (from the policy it was given under).
- Policies and days that exist keep working as they did. Down: the old code knows no "days" and no "mix", so these become
  "monthly" (the same days a year) and "carry" (the same limit); no row of the ledger is lost.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0078"
down_revision: Union[str, None] = "0077"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("leave_policies", sa.Column("every_days", sa.Integer()))
    op.add_column("leave_policies", sa.Column("credit_days", sa.Numeric(6, 2)))
    op.add_column("leave_policies", sa.Column("encash_limit", sa.Numeric(6, 2)))
    op.add_column(
        "leave_policies", sa.Column("pay_next_year", sa.Boolean(), nullable=False, server_default=sa.true())
    )
    op.add_column(
        "leave_ledger", sa.Column("own_year", sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade() -> None:
    op.execute("UPDATE leave_policies SET credit_every = 'monthly' WHERE credit_every = 'days'")
    op.execute("UPDATE leave_policies SET unused = 'carry' WHERE unused = 'mix'")
    op.drop_column("leave_ledger", "own_year")
    op.drop_column("leave_policies", "pay_next_year")
    op.drop_column("leave_policies", "encash_limit")
    op.drop_column("leave_policies", "credit_days")
    op.drop_column("leave_policies", "every_days")
