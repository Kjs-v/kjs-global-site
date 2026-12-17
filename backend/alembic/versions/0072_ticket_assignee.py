"""Tickets: one assignee at a time; everyone else linked to the ticket is a member

Revision ID: 0072
Revises: 0071

- New column tickets.assignee_id (NULL: unassigned), indexed, SET NULL when the person is deleted.
- The table ticket_assignees stays and now means the ticket's members (past assignees, people added by hand, and
  the assignee). Nothing is removed from it.
- Tickets that have people now get the FIRST one assigned (earliest assigned_at, then the lowest user id) as their
  assignee; the others stay members (decided 17 Dec; tested in tests/test_ticket_one_assignee.py). People who
  have left (not active) come last: an active person on the ticket is picked over someone who left, so the
  ticket isn't seen as unassigned and handed to someone new. Only when nobody on it is active does the first
  one assigned become the assignee anyway.
- Down: the column goes (members are untouched, so every member is again an assignee).
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0072"
down_revision: Union[str, None] = "0071"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FIRST_ASSIGNED = (
    "UPDATE tickets t SET assignee_id = f.user_id FROM ("
    "SELECT DISTINCT ON (ta.ticket_id) ta.ticket_id, ta.user_id FROM ticket_assignees ta "
    "JOIN users u ON u.id = ta.user_id "
    "ORDER BY ta.ticket_id, (u.status <> 'active'), ta.assigned_at, ta.user_id) f "
    "WHERE f.ticket_id = t.id AND t.assignee_id IS NULL"
)


def upgrade() -> None:
    op.add_column(
        "tickets",
        sa.Column("assignee_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_tickets_assignee_id", "tickets", ["assignee_id"])
    op.execute(FIRST_ASSIGNED)


def downgrade() -> None:
    op.drop_index("ix_tickets_assignee_id", table_name="tickets")
    op.drop_column("tickets", "assignee_id")
