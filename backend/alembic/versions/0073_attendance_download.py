"""attendance.download: whoever sees team attendance today keeps the Excel

Revision ID: 0073
Revises: 0072

Downloading the team report needs its own permission now (seeing it on screen: attendance.manage). Everyone who has
attendance.manage gets it: roles, each person's copy of their role's permissions, and personal extras. Safe to run again.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0073"
down_revision: Union[str, None] = "0072"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PLACES = (("roles", "permissions"), ("users", "role_permissions"), ("users", "permissions"))


def upgrade() -> None:
    for table, col in PLACES:
        op.get_bind().execute(
            sa.text(
                f"UPDATE {table} SET {col} = {col} || CAST('[\"attendance.download\"]' AS jsonb) "
                f"WHERE {col} @> CAST('[\"attendance.manage\"]' AS jsonb) "
                f"AND NOT {col} @> CAST('[\"attendance.download\"]' AS jsonb)"
            )
        )


def downgrade() -> None:
    for table, col in PLACES:
        op.get_bind().execute(sa.text(f"UPDATE {table} SET {col} = {col} - 'attendance.download'"))
