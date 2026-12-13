"""Tickets: no "New" status any more; tickets that were New are Open

Revision ID: 0060
Revises: 0059

- Decided by Nishita (13 Dec 2026, the Tasks & Track redesign): a ticket starts as Open, there is no New.
- Every ticket with status New becomes Open (its history in ticket_events keeps "New": it was true then).
- The saved ticket settings (ticket_settings row 1) lose New from their status list. If that list has no Open
  (a super admin renamed or removed it), Open is put first, so the moved tickets have a status that exists. If New
  was first (where a new ticket starts), Open moves to the top, so new tickets start Open, never in a done status.
- Down: New goes back to the top of the saved list; the tickets stay Open (which ones were New is not known).
"""

import json
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0060"
down_revision: Union[str, None] = "0059"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _statuses(bind) -> tuple[dict, list] | None:
    row = bind.execute(sa.text("SELECT data FROM ticket_settings WHERE id = 1")).first()
    if row is None or not isinstance(row[0], dict) or not isinstance(row[0].get("statuses"), list):
        return None  # nothing saved: the code's starting list applies (it has no New)
    return row[0], row[0]["statuses"]


def _save(bind, data: dict) -> None:
    bind.execute(
        sa.text("UPDATE ticket_settings SET data = CAST(:d AS jsonb), version = version + 1 WHERE id = 1"),
        {"d": json.dumps(data)},
    )


def upgrade() -> None:
    bind = op.get_bind()
    saved = _statuses(bind)
    if saved is not None:
        data, statuses = saved
        is_key = lambda s, k: isinstance(s, dict) and s.get("key") == k  # noqa: E731
        new_first = bool(statuses) and is_key(statuses[0], "New")
        kept = [s for s in statuses if not is_key(s, "New")]
        opens = [s for s in kept if is_key(s, "Open")]
        if not opens:
            kept.insert(0, {"key": "Open", "done": False})
        elif new_first and not is_key(kept[0], "Open"):
            # New was where a new ticket starts: Open takes its place (not whatever came next, maybe a done one)
            kept.remove(opens[0])
            kept.insert(0, opens[0])
        if kept != statuses:
            data["statuses"] = kept
            _save(bind, data)
    bind.execute(sa.text("UPDATE tickets SET status = 'Open' WHERE status = 'New'"))


def downgrade() -> None:
    bind = op.get_bind()
    saved = _statuses(bind)
    if saved is not None:
        data, statuses = saved
        if not any(isinstance(s, dict) and s.get("key") == "New" for s in statuses):
            data["statuses"] = [{"key": "New", "done": False}, *statuses]
            _save(bind, data)
