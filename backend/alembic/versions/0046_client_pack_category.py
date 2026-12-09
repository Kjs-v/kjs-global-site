"""Client packs: an optional product category (the home ring shows only packs of categories that are on; a category
page and the products page show that category's packs)

Revision ID: 0046
Revises: 0045
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0046"
down_revision: Union[str, None] = "0045"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Empty for every pack today (= general: shown on the home ring as before). Chosen in Admin > Website builder.
    # A category deleted later leaves its packs general, never breaks them.
    op.add_column("client_packs", sa.Column("category_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_client_packs_category_id",
        "client_packs",
        "categories",
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_client_packs_category_id", "client_packs", type_="foreignkey")
    op.drop_column("client_packs", "category_id")
