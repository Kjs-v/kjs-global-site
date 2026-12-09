"""Website builder: site_sections (each page's sections, their order, on/off) and client_packs (the packs we make
for clients, shown in the home carousel and the "Packs we make" grid).

site_sections is filled with today's default order (the same as site_builder_service.PAGES), so the new look's
pages show every section until an admin changes it. client_packs starts empty (the photos are uploaded in Admin >
Website builder). Only adds tables: the old code ignores them.

Number 0042: 0041 is notification_copies (on main).

Revision ID: 0042
Revises: 0041
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0042"
down_revision: Union[str, None] = "0041"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Frozen copy of the defaults at the time of this migration (never import app code into a migration)
DEFAULTS = {
    "home": ["home_hero", "stats", "offer_line"],
    "products": ["product_tabs", "featured_ring", "category_tiles", "product_lists"],
    "category": ["product_tabs", "product_list", "client_packs"],
    "product": ["product_intro", "type_nav", "pack_picker", "moq_flow", "enquiry"],
    "private_label": ["product_tabs", "label_demo", "label_route", "enquiry"],
}


def _stamps() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    sections = op.create_table(
        "site_sections",
        *_stamps(),
        sa.Column("page", sa.String(30), nullable=False),
        sa.Column("section", sa.String(40), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("page", "section", name="uq_site_sections_page_section"),
    )
    op.create_table(
        "client_packs",
        *_stamps(),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("client", sa.String(60), nullable=False, server_default=""),
        sa.Column("photo_file_id", sa.Integer(), sa.ForeignKey("files.id"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
    )
    op.bulk_insert(
        sections,
        [
            {"page": page, "section": section, "sort_order": i, "is_active": True}
            for page, names in DEFAULTS.items()
            for i, section in enumerate(names)
        ],
    )


def downgrade() -> None:
    op.drop_table("client_packs")
    op.drop_table("site_sections")
