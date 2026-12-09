"""Real roles (Part 3): the roles table, each person's role, and the 5 starting roles

Revision ID: 0044
Revises: 0043

- roles: a named bundle of permissions (models/role.py). users.role_id + users.role_permissions (a copy of the
  role's permissions, kept in step by role_service).
- The 5 starting roles (uiRestructUpdate.md 7.2, decision 15). tech@kjsindia.com becomes Super admin (decision 16);
  if staff exist but that account doesn't, the migration STOPS with a message (create it first, then run again).
  An empty database (a new install, the tests) gets the roles and no super admin yet.
- Today's admins -> Admin, everyone else -> Staff (their own extra ticks stay, on top). users.role is kept.
- Running it again changes nothing: roles are added only if missing, and only people without a role are given one.
"""

import json
import os
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0044"
down_revision: Union[str, None] = "0043"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SUPER_ADMIN_EMAIL = "tech@kjsindia.com"

# Frozen copies (as of this migration): a later change to app/core/permissions.py never changes what this did
ALL = [
    "leads.view",
    "leads.view_all",
    "catalog.edit",
    "staff.approve",
    "audit.view",
    "calendar.edit",
    "attendance.manage",
    "boards.manage",
    "assign.manage",
    "content.edit",
    "website.layout",
    "tasks.assign",
    "files.approve",
    "insights.view",
    "monitoring.view",
    "monitoring.approve",
    "roles.give_equal",
    "roles.manage",
]
STARTING = [
    # name, permissions, is_locked, is_default
    ("Super admin", ALL, True, False),
    ("Admin", [p for p in ALL if p != "roles.manage"], False, False),
    (
        "HR",
        ["staff.approve", "attendance.manage", "calendar.edit", "tasks.assign", "audit.view"],
        False,
        False,
    ),
    (
        "Manager",
        [
            "leads.view",
            "leads.view_all",
            "boards.manage",
            "assign.manage",
            "tasks.assign",
            "monitoring.view",
            "monitoring.approve",
        ],
        False,
        False,
    ),
    ("Staff", ["leads.view"], False, True),
]


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("permissions", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("uq_roles_name_lower", "roles", [sa.text("lower(name)")], unique=True)
    # One default role at most (new sign-ups get it)
    op.create_index(
        "uq_roles_one_default", "roles", ["is_default"], unique=True, postgresql_where=sa.text("is_default")
    )
    op.add_column("users", sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="RESTRICT")))
    op.create_index("ix_users_role_id", "users", ["role_id"])
    op.add_column(
        "users", sa.Column("role_permissions", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb"))
    )
    fill()


def fill() -> None:
    """The starting roles and everyone's role. Safe to run again (only what is missing)."""
    conn = op.get_bind()
    for name, perms, locked, default in STARTING:
        conn.execute(
            sa.text(
                # CAST(:n AS varchar): :n is used twice, and the driver must give both the same type
                "INSERT INTO roles (name, permissions, is_locked, is_default) "
                "SELECT CAST(:n AS varchar), CAST(:p AS jsonb), :l, :d "
                "WHERE NOT EXISTS (SELECT 1 FROM roles WHERE lower(name) = lower(CAST(:n AS varchar)))"
            ),
            {"n": name, "p": json.dumps(perms), "l": locked, "d": default},
        )
    # Only people with access to lose: leftover pending or rejected sign-ups don't block the migration
    staff = conn.scalar(sa.text("SELECT count(*) FROM users WHERE status = 'active'"))
    # Only an ACTIVE account: a disabled or pending one would leave nobody able to manage roles
    tech = conn.scalar(
        sa.text("SELECT id FROM users WHERE lower(email) = :e AND status = 'active'"),
        {"e": SUPER_ADMIN_EMAIL},
    )
    # The tests' database keeps rows from the last run until the tests empty it (after migrating): only they set this
    if staff and tech is None and os.environ.get("KJS_ROLES_ALLOW_NO_SUPER_ADMIN") != "1":
        raise RuntimeError(
            f"Roles migration stopped: there are {staff} staff accounts but no active {SUPER_ADMIN_EMAIL} account to "
            f"make the super admin (decision 16). Create it (or switch it on) in Admin > Manage employees, then run "
            f"`alembic upgrade head` again. Nothing was changed."
        )
    role_of = dict(conn.execute(sa.text("SELECT name, id FROM roles")).all())

    def give(where: str, role: str, as_admin: bool, params: dict | None = None) -> None:
        perms = next(p for n, p, _, _ in STARTING if n == role)
        # leads.view was copied into everyone's own extras before roles: it comes from the role now (Staff has it), so
        # it's taken out of the extras, or removing it from a role later would change nothing (`- 'x'` drops it)
        conn.execute(
            sa.text(
                f"UPDATE users SET role_id = :r, role_permissions = CAST(:p AS jsonb), role = :legacy, "
                f"permissions = CASE WHEN CAST(:p AS jsonb) ? 'leads.view' THEN permissions - 'leads.view' ELSE permissions END "
                f"WHERE role_id IS NULL AND {where}"
            ),
            {
                "r": role_of[role],
                "p": json.dumps(perms),
                "legacy": "admin" if as_admin else "employee",
                **(params or {}),
            },
        )

    if tech is not None:
        give("id = :t", "Super admin", True, {"t": tech})
    give("role = 'admin'", "Admin", True)
    give("TRUE", "Staff", False)


def give_back_role_permissions() -> None:
    """Before the role columns go: each non-admin's role permissions are merged into their own list, so the old rule
    (leads.view + their list) gives them the same access as their role did (HR, Manager, a custom role)."""
    op.get_bind().execute(
        sa.text(
            "UPDATE users SET permissions = (SELECT coalesce(jsonb_agg(DISTINCT x), '[]'::jsonb) "
            "FROM jsonb_array_elements(permissions || role_permissions) AS x) "
            "WHERE role_id IS NOT NULL AND role <> 'admin'"
        )
    )


def downgrade() -> None:
    give_back_role_permissions()
    op.drop_column("users", "role_permissions")
    op.drop_index("ix_users_role_id", "users")
    op.drop_column("users", "role_id")
    op.drop_index("uq_roles_one_default", "roles")
    op.drop_index("uq_roles_name_lower", "roles")
    op.drop_table("roles")
