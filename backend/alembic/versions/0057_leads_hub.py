"""Leads page: assign many at once, one ticket each, take-back for enquiries too (plan E)

Revision ID: 0057
Revises: 0056

- assignment_items: what one assignment (one ticket, one person) holds, leads and/or imported records. The ticket
  closes when none of them is still open with that person.
- leads.handed_at: when the leads page gave this enquiry to its person (NULL = not given from there). Still "new"
  take_back_days working days later -> unassigned again. leads.handed_warned_on: the day-before bell.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0057"
down_revision: Union[str, None] = "0056"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assignment_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=True),
        sa.Column(
            "record_id", sa.Integer(), sa.ForeignKey("buyer_records.id", ondelete="CASCADE"), nullable=True
        ),
        sa.CheckConstraint("(lead_id IS NULL) <> (record_id IS NULL)", name="ck_assignment_items_one_kind"),
    )
    op.create_index("ix_assignment_items_ticket_id", "assignment_items", ["ticket_id"])
    op.create_index("ix_assignment_items_lead_id", "assignment_items", ["lead_id"])
    op.create_index("ix_assignment_items_record_id", "assignment_items", ["record_id"])
    op.add_column("leads", sa.Column("handed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("leads", sa.Column("handed_warned_on", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("leads", "handed_warned_on")
    op.drop_column("leads", "handed_at")
    op.drop_table("assignment_items")
