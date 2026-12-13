"""Each person's portal colours: users.theme (light | dark)

Revision ID: 0059
Revises: 0058

- users.theme: the light / dark choice from the Profile page switch (config/portal.ini theme_toggle). Kept on the
  account (decided by Nishita, 13 Dec 2026), so it follows the person to every browser and device.
- Everyone starts on light (the server default fills every existing row).
- Down: the column goes; the code before this change never reads it.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0059"
down_revision: Union[str, None] = "0058"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("theme", sa.String(10), nullable=False, server_default="light"))
    # Only the two known values: a typo written straight into the database can't reach the browser
    op.create_check_constraint("ck_users_theme", "users", "theme IN ('light', 'dark')")


def downgrade() -> None:
    op.drop_constraint("ck_users_theme", "users", type_="check")
    op.drop_column("users", "theme")
