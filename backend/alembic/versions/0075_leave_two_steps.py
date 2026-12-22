"""Leave: two approvals, the employee's manager and then HR

Revision ID: 0075
Revises: 0074

- leave_requests.stage (manager | hr) and manager_id (HR gave the manager step to someone else). Nothing is removed.
- leave_approvals: what happened at each step.
- Requests already decided: stage = hr. Requests waiting now start at the manager step; with no active manager they go
  to HR, recorded as "skipped, no manager".
- Their old bells (for whoever had attendance.manage) are closed, and the person who decides now gets a new one.
- Down: the columns and the history go; the requests and their final status stay.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0075"
down_revision: Union[str, None] = "0074"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "leave_requests", sa.Column("stage", sa.String(10), nullable=False, server_default="manager")
    )
    op.add_column(
        "leave_requests",
        sa.Column("manager_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.create_table(
        "leave_approvals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "request_id",
            sa.Integer(),
            sa.ForeignKey("leave_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step", sa.String(10), nullable=False),
        sa.Column("decision", sa.String(12), nullable=False),
        sa.Column("by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("to_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("comment", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_leave_approvals_request_id", "leave_approvals", ["request_id"])
    start_waiting_requests()


def start_waiting_requests() -> None:
    run = op.get_bind().execute
    run(sa.text("UPDATE leave_requests SET stage = 'hr' WHERE status <> 'pending'"))
    run(
        sa.text(
            "WITH gone AS (UPDATE leave_requests r SET stage = 'hr' FROM users u WHERE r.status = 'pending' "
            "AND r.stage = 'manager' AND u.id = r.user_id AND NOT EXISTS (SELECT 1 FROM users m "
            "WHERE m.id = u.reporting_to AND m.id <> u.id AND m.status = 'active') RETURNING r.id) "
            "INSERT INTO leave_approvals (request_id, step, decision, comment) "
            "SELECT id, 'manager', 'skipped', 'No manager' FROM gone"
        )
    )
    # The old bells opened a page these people may not decide on any more
    old = "kind = 'leave.request' AND link LIKE '/admin/team-attendance?leave=%'"
    run(sa.text(f"UPDATE notifications SET read_at = now() WHERE {old} AND read_at IS NULL"))
    run(
        sa.text(
            f"UPDATE notifications SET email_status = 'skipped' WHERE {old} "
            "AND email_status IN ('pending', 'sending')"
        )
    )
    run(
        sa.text(
            'UPDATE chat_messages SET meta = meta || CAST(\'{"done": "Now decided in two steps"}\' AS jsonb) '
            "WHERE sender_id IS NULL AND meta ->> 'kind' = 'leave.request' AND meta ->> 'done' IS NULL"
        )
    )
    hr = "CAST('[\"leave.approve_hr\"]' AS jsonb)"
    run(
        sa.text(
            "INSERT INTO notifications (user_id, kind, title, body, link, email_status) "
            "SELECT p.id, 'leave.request', left(u.name || ' asked for leave: ' || "
            "to_char(r.start_date, 'DD Mon YYYY'), 200), 'Approve or reject it on the Leave to approve page.', "
            "'/employee/leave-approvals?leave=' || r.id || '&step=' || r.stage, 'skipped' "
            "FROM leave_requests r JOIN users u ON u.id = r.user_id JOIN users p ON p.status = 'active' "
            "AND p.id <> u.id AND ((r.stage = 'manager' AND p.id = u.reporting_to) OR (r.stage = 'hr' AND "
            f"(p.role_permissions @> {hr} OR p.permissions @> {hr} OR (p.role_id IS NULL AND p.role = 'admin')))) "
            "WHERE r.status = 'pending'"
        )
    )


def downgrade() -> None:
    op.drop_table("leave_approvals")
    op.drop_column("leave_requests", "manager_id")
    op.drop_column("leave_requests", "stage")
