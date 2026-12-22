"""Leave balances: types, policies, the append-only ledger, the go-live date, and three permissions

Revision ID: 0074
Revises: 0073

- leave_types starts with today's four (casual, sick, earned, unpaid) and NO number of days: HR sets the policies.
- leave_ledger is append-only: a trigger refuses UPDATE and DELETE (only app/clean_test_data.py may empty it).
- leave.approve_hr, leave.manage and leave.adjust go to the roles HR, Admin and Super admin and their people.
- Nothing existing changes: leave_requests is not touched, and everyone starts at 0.
- Down: the tables go, so do any balances in them; the permissions are taken away.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0074"
down_revision: Union[str, None] = "0073"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KEYS = ("leave.approve_hr", "leave.manage", "leave.adjust")
ROLES = "(is_locked OR lower(name) IN ('hr', 'admin', 'super admin'))"


def _stamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def upgrade() -> None:
    types = op.create_table(
        "leave_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(30), nullable=False, unique=True),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("paid", sa.Boolean(), nullable=False),
        sa.Column("half_day", sa.Boolean(), nullable=False),
        sa.Column("needs_document", sa.Boolean(), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("departments", JSONB(), nullable=False),
        sa.Column("min_service_months", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        *_stamps(),
    )
    same = {
        "half_day": True,
        "needs_document": False,
        "archived": False,
        "departments": [],
        "min_service_months": 0,
    }
    op.bulk_insert(
        types,
        [
            {"code": code, "name": name, "paid": paid, "sort_order": n, **same}
            for n, (code, name, paid) in enumerate(
                [
                    ("casual", "Casual leave", True),
                    ("sick", "Sick leave", True),
                    ("earned", "Earned leave", True),
                    ("unpaid", "Unpaid leave", False),
                ],
                1,
            )
        ],
    )
    op.create_table(
        "leave_policies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("leave_type_id", sa.Integer(), sa.ForeignKey("leave_types.id"), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("entitlement", sa.Numeric(6, 2), nullable=False),
        sa.Column("cycle_start_month", sa.Integer(), nullable=False),
        sa.Column("credit_every", sa.String(12), nullable=False),
        sa.Column("credit_months", JSONB(), nullable=False),
        sa.Column("timing", sa.String(10), nullable=False),
        sa.Column("prorate", sa.Boolean(), nullable=False),
        sa.Column("unused", sa.String(10), nullable=False),
        sa.Column("carry_limit", sa.Numeric(6, 2)),
        sa.Column("carry_expires_months", sa.Integer()),
        sa.Column("allow_advance", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        *_stamps(),
        sa.UniqueConstraint("leave_type_id", "effective_from", name="uq_leave_policies_type_from"),
        sa.CheckConstraint("entitlement >= 0", name="ck_leave_policies_entitlement"),
    )
    op.create_table(
        "leave_ledger",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("leave_type_id", sa.Integer(), sa.ForeignKey("leave_types.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("days", sa.Numeric(6, 2), nullable=False),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column("expires_on", sa.Date()),
        sa.Column("credit_id", sa.Integer(), sa.ForeignKey("leave_ledger.id")),
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("leave_requests.id")),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("idempotency_key", sa.String(120), nullable=False, unique=True),
        sa.CheckConstraint("days <> 0", name="ck_leave_ledger_days"),
    )
    op.create_index("ix_leave_ledger_user_type", "leave_ledger", ["user_id", "leave_type_id"])
    op.create_index("ix_leave_ledger_credit_id", "leave_ledger", ["credit_id"])
    op.create_index("ix_leave_ledger_request_id", "leave_ledger", ["request_id"])
    op.execute("""
        CREATE FUNCTION leave_ledger_block_changes() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND current_setting('kjs.clean_test_data', true) = 'on' THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'leave_ledger is append-only (% blocked): add a new row instead', TG_OP;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER leave_ledger_no_update_delete
        BEFORE UPDATE OR DELETE ON leave_ledger
        FOR EACH ROW EXECUTE FUNCTION leave_ledger_block_changes();
    """)
    op.create_table(
        "leave_balance_locks",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "leave_type_id",
            sa.Integer(),
            sa.ForeignKey("leave_types.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_table(
        "leave_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("go_live", sa.Date()),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_leave_settings_one_row"),
    )
    give_permissions()


def give_permissions() -> None:
    """Roles, and the copy of a role's permissions on each of its people. Safe to run again."""
    for key in KEYS:
        one = f"CAST('[\"{key}\"]' AS jsonb)"
        op.get_bind().execute(
            sa.text(
                f"UPDATE users SET role_permissions = role_permissions || {one} "
                f"WHERE role_id IN (SELECT id FROM roles WHERE {ROLES}) AND NOT role_permissions @> {one}"
            )
        )
        op.get_bind().execute(
            sa.text(
                f"UPDATE roles SET permissions = permissions || {one} WHERE {ROLES} AND NOT permissions @> {one}"
            )
        )


def take_permissions() -> None:
    for table, col in (("roles", "permissions"), ("users", "role_permissions"), ("users", "permissions")):
        for key in KEYS:
            op.get_bind().execute(sa.text(f"UPDATE {table} SET {col} = {col} - '{key}'"))


def downgrade() -> None:
    take_permissions()
    op.drop_table("leave_settings")
    op.drop_table("leave_balance_locks")
    op.drop_table("leave_ledger")
    op.execute("DROP FUNCTION leave_ledger_block_changes()")
    op.drop_table("leave_policies")
    op.drop_table("leave_types")
