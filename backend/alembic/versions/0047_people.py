"""People (the Employees window on the attendance page): date of birth, and the Admin role gets the 2 new keys

Revision ID: 0047
Revises: 0046

- users.date_of_birth: empty for everyone; the admin fills it in (Manage employees). Only the day and month are
  ever shown to others (the Upcoming birthdays tab).
- The Admin role (a starting role, unlocked) gets people.view and people.manage, so admins keep "every permission
  but roles.manage" (as ADMIN_BASE in app/core/permissions.py). Its people's copy (users.role_permissions) is
  refreshed in the same step and the role's version goes up (an open edit of the role must reload).
  The Super admin role needs nothing: it picks up every new permission at its next login (role_service).
  A role renamed from "Admin" is not touched: the super admin ticks the keys on it in Settings > Roles.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0047"
down_revision: Union[str, None] = "0046"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Frozen copy (as of this migration): a later change to app/core/permissions.py never changes what this does
KEYS = ("people.view", "people.manage")


def give_admin_role_keys() -> None:
    """The Admin role gets the keys it lacks; everyone with it gets a fresh sorted copy (as role_service.apply_role).
    Safe to run again: a role that has both keys is left alone (its version doesn't move)."""
    conn = op.get_bind()
    for key in KEYS:
        conn.execute(
            sa.text(
                "UPDATE roles SET permissions = permissions || jsonb_build_array(CAST(:k AS text)), version = version + 1 "
                "WHERE lower(name) = 'admin' AND NOT is_locked AND NOT (permissions ? CAST(:k AS text))"
            ),
            {"k": key},
        )
    conn.execute(
        sa.text(
            "UPDATE users u SET role_permissions = (SELECT coalesce(jsonb_agg(x ORDER BY x), '[]'::jsonb) "
            "FROM jsonb_array_elements_text(r.permissions) AS x) "
            "FROM roles r WHERE u.role_id = r.id AND lower(r.name) = 'admin' AND NOT r.is_locked"
        )
    )


def take_keys_back() -> None:
    """Rollback: the keys leave every role and person (own extra ticks too); the older code has no such permission."""
    conn = op.get_bind()
    for key in KEYS:
        conn.execute(
            sa.text(
                "UPDATE roles SET permissions = permissions - CAST(:k AS text), version = version + 1 "
                "WHERE permissions ? CAST(:k AS text)"
            ),
            {"k": key},
        )
        conn.execute(
            sa.text(
                "UPDATE users SET role_permissions = role_permissions - CAST(:k AS text), "
                "permissions = permissions - CAST(:k AS text) "
                "WHERE role_permissions ? CAST(:k AS text) OR permissions ? CAST(:k AS text)"
            ),
            {"k": key},
        )


def upgrade() -> None:
    op.add_column("users", sa.Column("date_of_birth", sa.Date(), nullable=True))
    give_admin_role_keys()


def downgrade() -> None:
    take_keys_back()
    op.drop_column("users", "date_of_birth")
