"""Lead harvesting permissions: whoever runs auto-assign (assign.manage) gets them to start

Revision ID: 0080
Revises: 0079

New permissions: harvest.view, harvest.work, harvest.manage (the lead platform worked from the portal) and
records.lead_agent (the lead agent's status on the Leads page, migration 0079). Everyone who has assign.manage gets all
four: roles, each person's copy of their role's permissions, and personal extras. Admins give them to others in
Settings > Roles. Safe to run again.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0080"
down_revision: Union[str, None] = "0079"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PLACES = (("roles", "permissions"), ("users", "role_permissions"), ("users", "permissions"))
NEW = ("harvest.view", "harvest.work", "harvest.manage", "records.lead_agent")
FROM = "assign.manage"


def upgrade() -> None:
    for key in NEW:
        for table, col in PLACES:
            op.get_bind().execute(
                sa.text(
                    f"UPDATE {table} SET {col} = {col} || CAST('[\"{key}\"]' AS jsonb) "
                    f"WHERE {col} @> CAST('[\"{FROM}\"]' AS jsonb) "
                    f"AND NOT {col} @> CAST('[\"{key}\"]' AS jsonb)"
                )
            )


def downgrade() -> None:
    for key in NEW:
        for table, col in PLACES:
            op.get_bind().execute(sa.text(f"UPDATE {table} SET {col} = {col} - '{key}'"))
