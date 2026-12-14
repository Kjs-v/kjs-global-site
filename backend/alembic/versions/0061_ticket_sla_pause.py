"""Tickets: On hold pauses the resolution SLA; leaving Open counts as the response

Revision ID: 0061
Revises: 0060

- Decided by Nishita (14 Dec 2026, from a Report a problem on Tasks & Track): while a ticket is On hold (or Waiting
  for reply) its resolution clock is paused, and moving a ticket out of Open in any way counts as responded.
- tickets.sla_paused_at: when the ticket went on hold (NULL: not paused).
- The saved ticket settings (ticket_settings row 1) get "pause": true on On hold and Waiting for reply (any
  capitals), unless that status is finished or the first one. No saved row: the code's starting list already has it.
- Tickets on hold now pause from today (agreed: no time is given back for before this migration), unless they are
  already late (a late ticket stays late).
- Open tickets that already left Open with no response yet are responded at the moment they left Open.
- Down: the column goes; the pause flags stay in the saved row (the older code ignores them).
"""

import json
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0061"
down_revision: Union[str, None] = "0060"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PAUSE = ("on hold", "waiting for reply")
# The starting SLA hours (ticket_settings_service.STARTING; a migration keeps its own copy), for an install that
# never saved its settings
START_HOURS = {"Critical": 4, "High": 9, "Medium": 27, "Low": 45}
START_DONE = ("Resolved", "Closed")


def _hours(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if 0 < v < 100_000 else None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("sla_paused_at", sa.DateTime(timezone=True), nullable=True))
    bind = op.get_bind()

    row = bind.execute(sa.text("SELECT data FROM ticket_settings WHERE id = 1")).first()
    data = row[0] if row is not None and isinstance(row[0], dict) else None
    statuses = data.get("statuses") if data else None
    if isinstance(statuses, list):
        valid = [
            s for s in statuses if isinstance(s, dict) and isinstance(s.get("key"), str) and s["key"].strip()
        ]
        first = valid[0]["key"] if valid else None
        for s in valid:
            if s["key"].casefold() in PAUSE and s.get("done") is not True and s["key"] != first:
                s["pause"] = True
        bind.execute(
            sa.text(
                "UPDATE ticket_settings SET data = CAST(:d AS jsonb), version = version + 1 WHERE id = 1"
            ),
            {"d": json.dumps(data)},
        )
        paused = [s["key"] for s in valid if s.get("pause") is True]
        done = [s["key"] for s in valid if s.get("done") is True]
    else:
        first, paused, done = "Open", ["On hold", "Waiting for reply"], list(START_DONE)
    sev = data.get("severities") if data else None
    if isinstance(sev, list):
        hours = {
            s["key"]: h
            for s in sev
            if isinstance(s, dict) and isinstance(s.get("key"), str) and (h := _hours(s.get("resolve_hours")))
        }
    else:
        hours = dict(START_HOURS)

    if paused:
        # Not late now: the deadline (sla_from or created_at + the severity's hours) is still ahead. A severity
        # with no SLA has no deadline: paused all the same (nothing to be late for).
        late = " OR ".join(
            f"(severity = :s{i} AND COALESCE(sla_from, created_at) + make_interval(secs => CAST(:h{i} AS double precision) * 3600) <= now())"
            for i in range(len(hours))
        )
        params = {f"s{i}": k for i, k in enumerate(hours)} | {
            f"h{i}": h for i, h in enumerate(hours.values())
        }
        bind.execute(
            sa.text(
                "UPDATE tickets SET sla_paused_at = now() WHERE deleted_at IS NULL AND status IN :paused"
                + (f" AND NOT ({late})" if late else "")
            ).bindparams(sa.bindparam("paused", expanding=True)),
            {"paused": paused, **params},
        )

    if first:
        # Responded when it first left Open (the oldest status row from Open, or from New: the first status before
        # 0060, whose rows kept "New"), also if it is back in Open now; finished tickets keep their history
        left = (
            "FROM ticket_events e WHERE e.ticket_id = t.id AND e.kind = 'status'"
            " AND (e.detail->>'from' = :first OR lower(e.detail->>'from') = 'new')"
        )
        bind.execute(
            sa.text(
                f"UPDATE tickets t SET first_response_at = (SELECT min(e.created_at) {left})"
                " WHERE t.first_response_at IS NULL AND t.deleted_at IS NULL"
                + (" AND t.status NOT IN :done" if done else "")
                + f" AND EXISTS (SELECT 1 {left})"
            ).bindparams(*([sa.bindparam("done", expanding=True)] if done else [])),
            {"first": first} | ({"done": done} if done else {}),
        )


def downgrade() -> None:
    op.drop_column("tickets", "sla_paused_at")
