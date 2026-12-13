"""One person per buyer: leads.person_id ties every enquiry of the same buyer together

Revision ID: 0058
Revises: 0057

- leads.person_id: the smallest lead id among the enquiries of one buyer. Same buyer = same phone (every digit,
  at least 6) OR same email (case ignored), also through a third enquiry (the old Contacts page rule,
  lead_service.group_contacts). The Leads page shows one row per person_id; giving a person gives all their open
  enquiries to one colleague (decided by Vineet, 13 Dec 2026).
- Filled here for every existing lead. New leads get it from lead_person_service.link when they are saved.
- Down: the column goes; the code before this change never reads it.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0058"
down_revision: Union[str, None] = "0057"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _keys(phone: str | None, email: str | None) -> list[str]:
    # The same keys as lead_person_service.keys_of (copied: a migration never imports app code, which changes later)
    out = []
    digits = "".join(ch for ch in (phone or "") if ch in "0123456789")
    # A placeholder ("0000000000", "1234567890") is nobody's number: it would make strangers one buyer
    if len(digits) >= 6 and len(set(digits)) > 1 and digits not in "01234567890123456789" and digits not in "98765432109876543210":
        out.append(f"p:{digits}")
    if email:
        out.append(f"e:{email.lower()}")
    return out


def upgrade() -> None:
    op.add_column("leads", sa.Column("person_id", sa.Integer(), nullable=True))
    # Every lookup reads coalesce(person_id, id) (a lead saved without the service is its own person): index that
    op.create_index("ix_leads_person", "leads", [sa.text("coalesce(person_id, id)")])
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, phone, email FROM leads ORDER BY id")).all()
    parent: dict[int, int] = {r.id: r.id for r in rows}  # union-find: each lead points towards its group's smallest id

    def top(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    first_with: dict[str, int] = {}
    for r in rows:
        for k in _keys(r.phone, r.email):
            a, b = top(r.id), top(first_with.setdefault(k, r.id))
            parent[max(a, b)] = min(a, b)
    by_person: dict[int, list[int]] = {}
    for r in rows:
        by_person.setdefault(top(r.id), []).append(r.id)
    for pid, ids in by_person.items():
        conn.execute(sa.text("UPDATE leads SET person_id = :p WHERE id = ANY(:ids)"), {"p": pid, "ids": ids})


def downgrade() -> None:
    op.drop_index("ix_leads_person", table_name="leads")
    op.drop_column("leads", "person_id")
