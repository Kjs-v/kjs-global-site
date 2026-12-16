"""Office TV screen: TVs connected with a pairing code

Revision ID: 0067
Revises: 0066

- screen_devices: one row per connected TV (name, the SHA-256 of its key, last seen, switched off). Not a user.
- screen_pairings: the short-lived "Connect this TV" codes; the TV's secret is stored as a SHA-256 only.
- Down: both tables go (every TV would have to be connected again).
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0067"
down_revision: Union[str, None] = "0066"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _user(name: str) -> sa.Column:
    return sa.Column(name, sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"))


def _at(name: str, now: bool = False) -> sa.Column:
    if now:
        return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    return sa.Column(name, sa.DateTime(timezone=True))


def upgrade() -> None:
    op.create_table(
        "screen_devices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("key_hash", sa.String(64), unique=True),
        _user("created_by"),
        _at("created_at", now=True),
        _at("last_seen_at"),
        _at("revoked_at"),
        _user("revoked_by"),
    )
    op.create_table(
        "screen_pairings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(6), nullable=False, index=True),
        sa.Column("secret_hash", sa.String(64), nullable=False, unique=True),
        _at("created_at", now=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("device_id", sa.Integer(), sa.ForeignKey("screen_devices.id", ondelete="CASCADE")),
        _at("picked_up_at"),
    )


def downgrade() -> None:
    op.drop_table("screen_pairings")
    op.drop_table("screen_devices")
