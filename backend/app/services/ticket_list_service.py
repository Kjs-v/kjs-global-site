"""Tickets: the list on Tasks & Track (filters, search, sort, pages) and the counts on its tiles.

Closed tickets (a "done" status) always come after the open ones, whatever the sort, so the work still to do is
on top.
"""

from datetime import datetime, timezone

from sqlalchemy import and_, case, exists, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.models.ticket import Ticket, TicketAssignee
from app.models.user import User
from app.services import ticket_settings_service
from app.services.ticket_service import _done_keys, _due, _hours, _keys, _out

SORTS = (
    "number",
    "title",
    "status",
    "severity",
    "kind",
    "project",
    "created",
    "response_due",
    "resolution_due",
    "escalated",
)


def _list_order(settings: dict, name: str, column):
    """Sort by the super admin's list order (New, Open, ... / Critical, High, ...); unknown keys last."""
    keys = _keys(settings, name)
    if not keys:
        return column
    return case(*[(column == k, i) for i, k in enumerate(keys)], else_=len(keys))


async def list_tickets(
    db: AsyncSession,
    user: User,
    *,
    status: list[str] | None = None,
    severity: list[str] | None = None,
    kind: list[str] | None = None,
    project: list[str] | None = None,
    assignee: list[int] | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    q: str = "",
    escalated: bool | None = None,
    sort: str = "created",
    desc: bool = True,
    page: int = 1,
    size: int = 25,
) -> dict:
    """One page of tickets plus the counts on the tiles. assignee: user ids; 0 means "unassigned"."""
    settings = await ticket_settings_service.get_settings(db)
    size = max(1, min(size, cfg().tickets.page_size_max))
    page = max(1, page)
    done, now = _done_keys(settings), datetime.now(timezone.utc)
    has_people = exists().where(TicketAssignee.ticket_id == Ticket.id)

    # Postgres text has no NUL: take it out of the filter values
    status, severity, kind, project = (
        [v.replace("\x00", "") for v in x] if x else None for x in (status, severity, kind, project)
    )
    where = [Ticket.deleted_at.is_(None)]
    if status:
        where.append(Ticket.status.in_(status))
    if severity:
        where.append(Ticket.severity.in_(severity))
    if kind:
        where.append(Ticket.kind.in_(kind))
    if project:
        where.append(Ticket.project.in_(project))
    if escalated is not None:
        where.append(Ticket.escalated.is_(escalated))
    if assignee:
        people = [i for i in assignee if i]
        any_of = []
        if people:
            any_of.append(
                exists().where(TicketAssignee.ticket_id == Ticket.id, TicketAssignee.user_id.in_(people))
            )
        if 0 in assignee:
            any_of.append(~has_people)
        where.append(or_(*any_of))
    if date_from:
        where.append(Ticket.created_at >= date_from)
    if date_to:
        where.append(Ticket.created_at < date_to)
    text = " ".join(q.replace("\x00", "").split())[:100]  # Postgres text has no NUL
    if text:
        like = f"%{text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')}%"
        prefix = settings["prefix"].lower()
        num = text.lower().removeprefix(prefix)
        match = [Ticket.title.ilike(like, escape="\\"), Ticket.project.ilike(like, escape="\\")]
        if num.isascii() and num.isdigit() and len(num) <= 9:  # not superscripts like "²"
            match.append(Ticket.number == int(num))
        match.append(
            exists().where(
                TicketAssignee.ticket_id == Ticket.id,
                TicketAssignee.user_id == User.id,
                User.name.ilike(like, escape="\\"),
            )
        )
        where.append(or_(*match))

    columns = {
        "number": Ticket.number,
        "title": func.lower(Ticket.title),
        "status": _list_order(settings, "statuses", Ticket.status),
        "severity": _list_order(settings, "severities", Ticket.severity),
        "kind": func.lower(Ticket.kind),
        "project": func.lower(Ticket.project),
        "created": Ticket.created_at,
        "response_due": _due(settings, "respond_hours", now),
        "resolution_due": _due(settings, "resolve_hours", now),
        "escalated": Ticket.escalated,
    }
    col = columns.get(sort if sort in SORTS else "created")
    order = [col.desc().nulls_last() if desc else col.asc().nulls_last(), Ticket.id.desc()]
    if sort == "response_due":
        # Already answered: its response clock has stopped, so it is not urgent. Unanswered first, either way
        order.insert(0, Ticket.first_response_at.is_not(None))
    if done:
        order.insert(0, Ticket.status.in_(done))  # False (open) before True (closed)

    total = await db.scalar(select(func.count()).select_from(Ticket).where(*where))
    rows = (
        await db.scalars(select(Ticket).where(*where).order_by(*order).offset((page - 1) * size).limit(size))
    ).all()

    # The tiles count every ticket (not only this filter), so they stay a fixed reference
    live = [Ticket.deleted_at.is_(None)]
    open_ = and_(*live, Ticket.status.not_in(done)) if done else and_(*live)
    counts = (
        await db.execute(
            select(
                func.count().filter(open_),
                func.count().filter(and_(open_, _due(settings, "resolve_hours", now) < now))
                if _hours(settings, "resolve_hours")
                else literal(0),  # no severities: no SLA, nothing is late
                func.count().filter(and_(open_, ~has_people)),
                func.count().filter(
                    and_(
                        open_,
                        exists().where(
                            TicketAssignee.ticket_id == Ticket.id, TicketAssignee.user_id == user.id
                        ),
                    )
                ),
            ).select_from(Ticket)
        )
    ).one()
    by_status = dict(
        (await db.execute(select(Ticket.status, func.count()).where(*live).group_by(Ticket.status))).all()
    )
    return {
        "items": await _out(db, list(rows), settings),
        "total": total,
        "page": page,
        "size": size,
        "counts": {
            "open": counts[0],
            "breached": counts[1],
            "unassigned": counts[2],
            "mine": counts[3],
            "by_status": by_status,
        },
    }
