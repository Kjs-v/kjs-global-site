"""Tickets: no "New" status any more; tickets that were New are Open

Revision ID: 0060
Revises: 0059

- Decided by Nishita (13 Dec 2026, the Tasks & Track redesign): a ticket starts as Open, there is no New.
- Every ticket with status New becomes Open (its history in ticket_events keeps "New": it was true then).
- The saved ticket settings (ticket_settings row 1) lose New from their status list. If that list has no Open
  (a super admin renamed or removed it), Open is put first, so the moved tickets have a status that exists. If New
  was first (where a new ticket starts), Open moves to the top, so new tickets start Open, never in a done status.
  If a super admin made Open a done status, the New tickets go to the first unfinished status instead.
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

KEY_MAX = 60  # the same as ticket_settings_service.KEY_MAX (a migration keeps its own copy)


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


def _valid(x) -> bool:
    """An entry the app uses (ticket_settings_service._clean_list): a dict with a real text key."""
    k = x.get("key") if isinstance(x, dict) else None
    return isinstance(k, str) and bool(k.strip()) and "\x00" not in k and len(k) <= KEY_MAX


def _is(x, key: str) -> bool:
    """The same name whatever the capitals ("open" is Open), as the settings page compares names (casefold)."""
    return _valid(x) and x["key"].casefold() == key.casefold()


def _open_target(statuses: list) -> tuple[list, str | None]:
    """The new status list and the status the New tickets move to (None: leave them, no unfinished status at all).
    - New leaves the list.
    - The tickets go to Open when it exists unfinished; a missing Open is added where New was; an Open the super
      admin marked done is kept as it is, and the tickets go to the first unfinished status instead.
    - No New in the list: the list stays; the tickets go to an unfinished Open, else the first unfinished status.
    - New marked done by a super admin: its tickets go to the first done status (finished tickets stay finished).
    - Names match whatever the capitals (a saved "open" is Open, no second Open is added); the tickets move to the
      name exactly as saved, and tickets on New in any capitals move.
    - When New was the first status the app uses (where a new ticket starts), the target takes that place, so new
      tickets never start in whatever came next (maybe a done one)."""
    first = next((x for x in statuses if _valid(x)), None)
    new_first = first is not None and _is(first, "New")
    new_at = next((i for i, x in enumerate(statuses) if _is(x, "New")), None)
    kept = [x for x in statuses if not _is(x, "New")]
    unfinished = lambda x: _valid(x) and x.get("done") is not True  # noqa: E731
    if new_at is None:  # no New in the list: the list stays as the super admin made it
        opens = [x for x in kept if _is(x, "Open") and unfinished(x)]
        target = opens[0] if opens else next((x for x in kept if unfinished(x)), None)
        return statuses, target["key"] if target else None
    if statuses[new_at].get("done") is True:  # New was a finished status: its tickets stay finished
        target = next((x for x in kept if _valid(x) and x.get("done") is True), None)
        return (kept, target["key"]) if target else (statuses, None)
    opens = [x for x in kept if _is(x, "Open")]
    if not opens:
        target_entry = {"key": "Open", "done": False}
        kept.insert(
            0 if new_first else sum(1 for x in statuses[:new_at] if not _is(x, "New")),
            target_entry,
        )
    elif opens[0].get("done") is not True:
        target_entry = opens[0]
    else:  # Open is a finished status here: the first unfinished one instead
        target_entry = next((x for x in kept if unfinished(x)), None)
        if target_entry is None:
            return statuses, None
    if new_first:
        kept.remove(target_entry)
        at = next((i for i, x in enumerate(kept) if _valid(x)), len(kept))
        kept.insert(at, target_entry)
    return kept, target_entry["key"]


def upgrade() -> None:
    bind = op.get_bind()
    target = "Open"
    saved = _statuses(bind)
    if saved is not None:
        data, statuses = saved
        kept, target = _open_target(statuses)
        if target is None:
            return  # no unfinished status to move New tickets to: change nothing (a super admin must fix the list)
        if kept != statuses:
            data["statuses"] = kept
            _save(bind, data)
    # Any capitals ("new", "NEW"): the same name to the settings page; "New " and "Newer" are other names
    bind.execute(sa.text("UPDATE tickets SET status = :t WHERE lower(status) = 'new'"), {"t": target})


def downgrade() -> None:
    bind = op.get_bind()
    saved = _statuses(bind)
    if saved is not None:
        data, statuses = saved
        if not any(isinstance(s, dict) and s.get("key") == "New" for s in statuses):
            data["statuses"] = [{"key": "New", "done": False}, *statuses]
            _save(bind, data)
