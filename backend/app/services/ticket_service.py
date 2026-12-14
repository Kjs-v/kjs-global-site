"""Tickets: raise, list (filters, search, sort, pages) and take.

Everyone logged in sees every ticket and may work on it. Status, severity, type and project are keys from the super
admin's lists (ticket_settings_service). SLA hours count every hour: response is due `respond_hours` after the ticket
was raised (met by the first reply of someone other than the raiser, or by the ticket leaving Open), resolution
`resolve_hours` after (met when it reaches a "done" status). The resolution clock pauses while the ticket is in a
status marked "pause" (On hold): that time is added to its deadline.

Every change asks "Why?": the reason is saved with the change in ticket_events (the Activity tab).
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, case, exists, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.models.ticket import Ticket, TicketAssignee, TicketEvent
from app.models.user import User
from app.services import audit_service, notification_service, ticket_settings_service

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


def words(text: str) -> int:
    return len(text.split())


def _keys(settings: dict, name: str) -> list[str]:
    return [x["key"] for x in settings[name]]


def _done_keys(settings: dict) -> list[str]:
    return [x["key"] for x in settings["statuses"] if x.get("done")]


def _pause_keys(settings: dict) -> list[str]:
    return [x["key"] for x in settings["statuses"] if x.get("pause")]


def _hours(settings: dict, which: str) -> dict[str, float]:
    return {x["key"]: x[which] for x in settings["severities"] if x.get(which) is not None}  # None: no SLA


def check_reason(reason: str | None) -> str:
    """Every change needs a reason (it shows in Activity)."""
    r = " ".join((reason or "").replace("\x00", "").split())  # Postgres text has no NUL
    if not r:
        raise AppError(422, "reason_needed", "Write why you are making this change.")
    if len(r) > cfg().tickets.reason_max:
        raise AppError(
            422, "reason_too_long", f"Keep the reason under {cfg().tickets.reason_max} characters."
        )
    return r


async def _active_ids(db: AsyncSession, ids: list[int]) -> list[int]:
    """The ids that are active staff, in the order given, without repeats; any other id is refused."""
    want = list(dict.fromkeys(ids))
    if not want:
        return []
    found = set((await db.scalars(select(User.id).where(User.id.in_(want), User.status == "active"))).all())
    missing = [i for i in want if i not in found]
    if missing:
        raise AppError(422, "bad_assignee", "Pick assignees from the active staff list.", {"ids": missing})
    return want


def _check_item(settings: dict, name: str, value: str, label: str) -> str:
    if value not in _keys(settings, name):
        raise AppError(422, f"bad_{label}", f"Pick a {label} from the list.", {"value": value})
    return value


async def _out(db: AsyncSession, tickets: list[Ticket], settings: dict) -> list[dict]:
    """The rows the list shows, with assignees and the SLA due times worked out."""
    if not tickets:
        return []
    ids = [t.id for t in tickets]
    rows = (
        await db.execute(
            select(TicketAssignee.ticket_id, User.id, User.name)
            .join(User, User.id == TicketAssignee.user_id)
            .where(TicketAssignee.ticket_id.in_(ids))
            .order_by(TicketAssignee.assigned_at, User.name)
        )
    ).all()
    people: dict[int, list[dict]] = {}
    for tid, uid, name in rows:
        people.setdefault(tid, []).append({"id": uid, "name": name})
    raisers = {t.created_by for t in tickets if t.created_by}
    # A parent that was deleted is not shown (its sub-tickets stay, without the way back)
    parents = {t.parent_id for t in tickets if t.parent_id}
    live_parents = (
        set(
            (
                await db.scalars(select(Ticket.id).where(Ticket.id.in_(parents), Ticket.deleted_at.is_(None)))
            ).all()
        )
        if parents
        else set()
    )
    names = (
        dict((await db.execute(select(User.id, User.name).where(User.id.in_(raisers)))).all())
        if raisers
        else {}
    )
    respond, resolve = _hours(settings, "respond_hours"), _hours(settings, "resolve_hours")
    prefix = settings["prefix"]
    now = datetime.now(timezone.utc)
    out = []
    for t in tickets:
        r_h, s_h = (
            respond.get(t.severity),
            resolve.get(t.severity),
        )  # a severity removed from the list: no SLA
        out.append(
            {
                "id": t.id,
                "number": t.number,
                "label": f"{prefix}{t.number}",
                "title": t.title,
                "description": t.description,
                "status": t.status,
                "severity": t.severity,
                "kind": t.kind,
                "project": t.project,
                "sub_project": t.sub_project,
                "escalated": t.escalated,
                "parent_id": t.parent_id if t.parent_id in live_parents else None,
                "source": t.source,
                "page_path": t.page_path,  # where it came from: Report a problem's page, a board step, a lead
                "created_at": t.created_at,
                "updated_at": t.updated_at,
                "created_by": {"id": t.created_by, "name": names.get(t.created_by, "")}
                if t.created_by
                else None,
                "assignees": people.get(t.id, []),
                "first_response_at": t.first_response_at,
                "done_at": t.done_at,
                "response_due": t.created_at + timedelta(hours=r_h) if r_h is not None else None,
                "resolution_due": (t.sla_from or t.created_at) + timedelta(hours=s_h) + paused_for(t, now)
                if s_h is not None
                else None,
            }
        )
    return out


def paused_for(t: Ticket, now: datetime) -> timedelta:
    """How long the ticket has been on hold so far (0 if it isn't): its resolution deadline moves on by this."""
    return max(now - t.sla_paused_at, timedelta(0)) if t.sla_paused_at else timedelta(0)


def _due(settings: dict, which: str, now: datetime):
    """The start + this severity's SLA hours, as SQL (for sorting and the breached count). The resolution clock
    starts at sla_from (moved on reopen, a stricter severity or a finished pause), plus the time on hold so far; the
    response clock at created_at."""
    hours = _hours(settings, which)
    start = (
        func.coalesce(Ticket.sla_from, Ticket.created_at)
        + func.coalesce(func.greatest(literal(now) - Ticket.sla_paused_at, timedelta(0)), timedelta(0))
        if which == "resolve_hours"
        else Ticket.created_at
    )
    if not hours:
        return start
    return case(
        *[(Ticket.severity == k, start + timedelta(hours=h)) for k, h in hours.items()],
        else_=literal(None),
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
    done = _done_keys(settings)
    now = datetime.now(timezone.utc)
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


async def get_ticket(db: AsyncSession, ticket_id: int, lock: bool = False) -> Ticket:
    """lock: hold the row until commit (changes to one ticket then go one after the other)."""
    q = select(Ticket).where(Ticket.id == ticket_id)
    t = await db.scalar(q.with_for_update() if lock else q)
    if t is None or t.deleted_at is not None:
        raise AppError(404, "not_found", "This ticket doesn't exist or was deleted.")
    return t


async def one(db: AsyncSession, ticket_id: int) -> dict:
    settings = await ticket_settings_service.get_settings(db)
    return (await _out(db, [await get_ticket(db, ticket_id)], settings))[0]


async def create_ticket(
    db: AsyncSession,
    user: User | None,
    *,
    title: str,
    description: str,
    severity: str,
    kind: str,
    project: str,
    sub_project: str | None = None,
    assignee_ids: list[int] | None = None,
    parent_id: int | None = None,
    source: str = "portal",
    page_path: str | None = None,
    commit: bool = True,
) -> dict:
    """Raises a ticket in the first status of the list. Assignees are optional (none = it waits in the queue).
    commit=False: inside the caller's transaction (an order board, a lead); returns only id and number."""
    settings = await ticket_settings_service.get_settings(db, share=True)
    _check_item(settings, "severities", severity, "severity")
    _check_item(settings, "types", kind, "type")
    _check_item(settings, "projects", project, "project")
    subs = next(p.get("subs", []) for p in settings["projects"] if p["key"] == project)
    if sub_project and sub_project not in subs:
        raise AppError(422, "bad_sub_project", "Pick a sub project of this project.", {"value": sub_project})
    if parent_id is not None:
        await get_ticket(db, parent_id, lock=True)  # a parent deleted meanwhile: 404
    if not settings["statuses"]:
        raise AppError(409, "no_statuses", "The super admin must add at least one status first.")
    people = await _active_ids(db, assignee_ids or [])

    # NUL can't be stored by Postgres: dropped here too, whatever route the text came from (Report a problem)
    title, description = title.replace("\x00", ""), description.replace("\x00", "")
    page_path = page_path.replace("\x00", "") if page_path else page_path
    t = Ticket(
        title=" ".join(title.split()),
        description=description.strip(),
        status=settings["statuses"][0]["key"],
        severity=severity,
        kind=kind,
        project=project,
        sub_project=sub_project or None,
        created_by=user.id if user else None,  # None = the system (a job)
        parent_id=parent_id,
        source=source,
        page_path=page_path,
    )
    db.add(t)
    await db.flush()
    for uid in people:
        db.add(TicketAssignee(ticket_id=t.id, user_id=uid, assigned_by=user.id if user else None))
    db.add(
        TicketEvent(
            ticket_id=t.id,
            actor_id=user.id if user else None,
            kind="created",
            detail={"assignees": people, "parent_id": parent_id, "source": source}
            | ({} if user else {"system": True}),
        )
    )
    if parent_id is not None:  # the parent's Activity shows its new sub-ticket
        await db.refresh(t, ["number"])
        db.add(
            TicketEvent(
                ticket_id=parent_id,
                actor_id=user.id if user else None,
                kind="sub_ticket",
                detail={"child": t.id, "number": t.number},
            )
        )
    audit_service.record(
        db,
        actor=user,
        action="ticket.create",
        entity_type="ticket",
        entity_id=t.id,
        after={"title": t.title, "assignees": people},
    )
    await db.refresh(t, ["number"])  # made by the database at the insert
    # A report may hold a customer's details: its bell and email carry no text (open the ticket to read it)
    await tell(db, t, user, people, "ticket.assigned", "assigned to you", bell_text(t), settings["prefix"])
    from app.services import ticket_sla_service  # here: it imports this module

    if t.severity in ticket_sla_service.p1_keys(settings):
        await ticket_sla_service.p1_alert(db, t, user, settings)
    if not commit:
        return {"id": t.id, "number": t.number}
    await db.commit()
    await db.refresh(t)
    return (await _out(db, [t], settings))[0]


async def take(db: AsyncSession, user: User, ticket_id: int, reason: str) -> dict:
    """Adds me to the ticket's assignees (others stay). Taking a ticket you already have changes nothing."""
    why = check_reason(reason)
    t = await get_ticket(db, ticket_id, lock=True)  # same lock as update_ticket: the two never deadlock
    if t.status in _done_keys(await ticket_settings_service.get_settings(db)):
        raise AppError(409, "ticket_done", "This ticket is already done. Reopen it first.")
    # Two clicks at once (or two tabs) add one row only: the second insert does nothing
    added = await db.scalar(
        pg_insert(TicketAssignee)
        .values(ticket_id=t.id, user_id=user.id, assigned_by=user.id)
        .on_conflict_do_nothing(index_elements=["ticket_id", "user_id"])
        .returning(TicketAssignee.user_id)
    )
    if added is not None:
        db.add(
            TicketEvent(
                ticket_id=t.id,
                actor_id=user.id,
                kind="assignees",
                detail={"added": [user.id], "removed": []},
                reason=why,
            )
        )
        t.updated_at = datetime.now(timezone.utc)
        responded(t, user, t.updated_at)
        audit_service.record(
            db, actor=user, action="ticket.take", entity_type="ticket", entity_id=t.id, after={"reason": why}
        )
        prefix = (await ticket_settings_service.get_settings(db))["prefix"]
        await tell(db, t, user, {t.created_by}, "ticket.updated", f"{user.name} took it", why, prefix)
        await db.commit()
    return await one(db, t.id)


# ---------- Step 3: change a ticket, reopen, delete, Activity ----------

FIELDS = ("title", "description", "status", "severity", "kind", "project", "sub_project", "escalated")


def _snapshot(t: Ticket, people: list[int]) -> dict:
    return {f: getattr(t, f) for f in FIELDS} | {"assignees": sorted(people)}


async def _assignee_ids(db: AsyncSession, ticket_id: int) -> list[int]:
    return list(
        (await db.scalars(select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == ticket_id))).all()
    )


def responded(t: Ticket, user: User, now: datetime) -> None:
    """The response SLA is met by the first action of someone other than the raiser (a change, Take it, and from
    step 4 a comment), or by the ticket leaving the first status (Open), whoever moves it (left_first)."""
    if t.first_response_at is None and user.id != t.created_by:
        t.first_response_at = now


def left_first(t: Ticket, was: str, settings: dict, now: datetime) -> None:
    """A ticket moved out of the first status (Open) to any other has been responded to."""
    first = settings["statuses"][0]["key"] if settings["statuses"] else None
    if t.first_response_at is None and was == first and t.status != first:
        t.first_response_at = now


def end_pause(t: Ticket, event: TicketEvent, settings: dict, split: bool = False) -> bool:
    """The pause ends at this row: the ticket leaves its paused statuses (a status row), or its severity changes
    while on hold (split=True: the severity row ends this pause and update_ticket starts a new one at once, so the
    new severity counts from now). The row keeps when the pause began (detail.paused_since), so the SLA clock
    (ticket_sla_service.clock) gives that time back, now and whenever it is worked out again. Call before the row
    is added (a JSON detail changed after that is not saved). True: a pause ended (work the clock out again)."""
    if t.sla_paused_at is None or (not split and t.status in _pause_keys(settings)):
        return False
    event.detail = {**event.detail, "paused_since": t.sla_paused_at.isoformat()}
    t.sla_paused_at = None
    return True


def may_reopen(user: User, t: Ticket) -> bool:
    """A done ticket goes back to an open status only by the person who raised it or an admin."""
    return user.role == "admin" or t.created_by == user.id


async def update_ticket(
    db: AsyncSession,
    user: User,
    ticket_id: int,
    *,
    reason: str,
    changes: dict,
    add: list[int] | None = None,
    remove: list[int] | None = None,
) -> dict:
    """Changes any of FIELDS and the assignees in one go, with one reason. Each changed field becomes one Activity
    row (from -> to, with the reason) and the whole change one audit row, in the same transaction.
    The row is locked while it changes, so two people saving at once are applied one after the other."""
    why = check_reason(reason)
    settings = await ticket_settings_service.get_settings(db, share=True)
    t = await get_ticket(db, ticket_id, lock=True)
    people = await _assignee_ids(db, t.id)
    before = _snapshot(t, people)

    if "title" in changes:
        changes["title"] = " ".join(changes["title"].split())
    if "description" in changes:
        changes["description"] = changes["description"].strip()
    if "status" in changes:
        _check_item(settings, "statuses", changes["status"], "status")
    if "severity" in changes:
        _check_item(settings, "severities", changes["severity"], "severity")
    if "kind" in changes:
        _check_item(settings, "types", changes["kind"], "type")
    project = changes.get("project", t.project)
    if "project" in changes:
        _check_item(settings, "projects", project, "project")
        if project != t.project and "sub_project" not in changes:
            changes["sub_project"] = None  # the old sub project belongs to the old project
    if changes.get("sub_project"):
        subs = next((p.get("subs", []) for p in settings["projects"] if p["key"] == project), [])
        if changes["sub_project"] not in subs:
            raise AppError(422, "bad_sub_project", "Pick a sub project of this project.")
    elif "sub_project" in changes:
        changes["sub_project"] = None

    done = _done_keys(settings)
    if "status" in changes and t.status in done and changes["status"] not in done and not may_reopen(user, t):
        raise AppError(
            403, "reopen_not_allowed", "Only the person who raised it or an admin can reopen a ticket."
        )

    adding = [i for i in await _active_ids(db, add or []) if i not in people]
    removing = [i for i in dict.fromkeys(remove or []) if i in people and i not in adding]

    now = datetime.now(timezone.utc)
    events = []
    for f in FIELDS:
        if f in changes and changes[f] != getattr(t, f):
            events.append(
                TicketEvent(
                    ticket_id=t.id,
                    actor_id=user.id,
                    kind=f,
                    detail={"from": getattr(t, f), "to": changes[f]},
                    reason=why,
                )
            )
            setattr(t, f, changes[f])
    if "status" in changes and before["status"] != t.status:
        if t.status in done and before["status"] not in done:
            t.done_at = now
        elif t.status not in done:
            t.done_at = None
        left_first(t, before["status"], settings, now)
        end_pause(t, next(e for e in events if e.kind == "status"), settings)
    if adding or removing:
        for uid in adding:
            db.add(TicketAssignee(ticket_id=t.id, user_id=uid, assigned_by=user.id))
        if removing:
            await db.execute(
                TicketAssignee.__table__.delete().where(
                    TicketAssignee.ticket_id == t.id, TicketAssignee.user_id.in_(removing)
                )
            )
        events.append(
            TicketEvent(
                ticket_id=t.id,
                actor_id=user.id,
                kind="assignees",
                detail={"added": adding, "removed": removing},
                reason=why,
            )
        )
    if not events:
        raise AppError(422, "nothing_changed", "Nothing changed.")
    if before["severity"] != t.severity and t.status in _pause_keys(settings):
        end_pause(t, next(e for e in events if e.kind == "severity"), settings, split=True)
    for e in events:
        db.add(e)
    t.updated_at = now
    responded(t, user, now)
    after = _snapshot(t, [i for i in people if i not in removing] + adding)
    audit_service.record(
        db,
        actor=user,
        action="ticket.update",
        entity_type="ticket",
        entity_id=t.id,
        before=_json(before),
        after=_json(after),
    )
    p = settings["prefix"]
    from app.services import ticket_sla_service  # here: it imports this module

    if before["status"] != t.status or before["severity"] != t.severity:
        await ticket_sla_service.set_clock(db, t, settings)
    clock_moved = before["status"] != t.status or before["severity"] != t.severity
    if clock_moved and t.status in _pause_keys(settings) and t.sla_paused_at is None:
        # On hold (just put there, its severity just changed, or late until a lower severity): the clock pauses from
        # now, unless it is late (a late ticket stays late)
        h = _hours(settings, "resolve_hours").get(t.severity)
        if h is None or (t.sla_from or t.created_at) + timedelta(hours=h) > now:
            # The database's time, as the Activity row that will end the pause gets (one clock for both ends)
            t.sla_paused_at = await db.scalar(select(func.now()))

    p1 = ticket_sla_service.p1_keys(settings)
    # Becoming an open P1 (raised to P1 while open, or reopened as P1) alerts once per incident (see p1_sent)
    became_open_p1 = t.severity in p1 and t.status not in done
    moved_in = before["severity"] not in p1 or before["status"] in done
    if became_open_p1 and moved_in and not await ticket_sla_service.p1_sent(db, t, done, p1):
        await ticket_sla_service.p1_alert(db, t, user, settings)
    await tell(db, t, user, adding, "ticket.assigned", f"{user.name} assigned it to you", why, p)
    if before["status"] != t.status:  # the raiser and the people on it hear about a new status
        told = ({t.created_by} | set(after["assignees"])) - set(adding)  # the newly added already heard
        await tell(db, t, user, told, "ticket.updated", f"{user.name} moved it to {t.status}", why, p)
    await db.commit()
    return await one(db, t.id)


def _json(d: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in d.items()}


async def delete_ticket(db: AsyncSession, user: User, ticket_id: int, reason: str) -> None:
    """The super admin deletes a ticket (kept in the database with deleted_at, so the audit trail stays)."""
    why = check_reason(reason)
    t = await get_ticket(db, ticket_id)
    t.deleted_at = datetime.now(timezone.utc)
    db.add(TicketEvent(ticket_id=t.id, actor_id=user.id, kind="deleted", detail={}, reason=why))
    audit_service.record(
        db,
        actor=user,
        action="ticket.delete",
        entity_type="ticket",
        entity_id=t.id,
        before={"title": t.title, "status": t.status},
        after={"reason": why},
    )
    await db.commit()


async def events(db: AsyncSession, ticket_id: int) -> list[dict]:
    """The Activity tab: every change with who, when and why, oldest first."""
    await get_ticket(db, ticket_id)
    rows = (
        await db.execute(
            select(TicketEvent, User.name)
            .outerjoin(User, User.id == TicketEvent.actor_id)
            .where(TicketEvent.ticket_id == ticket_id)
            .order_by(TicketEvent.created_at, TicketEvent.id)
            .limit(1000)
        )
    ).all()
    ids = {
        i
        for e, _ in rows
        if e.kind == "assignees"
        for i in (e.detail or {}).get("added", []) + (e.detail or {}).get("removed", [])
    }
    names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(ids)))).all()) if ids else {}
    return [
        {
            "id": e.id,
            "kind": e.kind,
            "detail": e.detail or {},
            "reason": e.reason,
            "actor": {"id": e.actor_id, "name": name or ""} if e.actor_id else None,
            "names": {str(i): names.get(i, "") for i in ids if e.kind == "assignees"}
            if e.kind == "assignees"
            else {},
            "created_at": e.created_at,
        }
        for e, name in rows
    ]


# ---------- Step 4: telling people (bell + email copy, notification_service) ----------


def link(ticket_id: int) -> str:
    """Opens the ticket's panel on Tasks & Track."""
    return f"/employee/tasks?ticket={ticket_id}"


async def tell(
    db: AsyncSession,
    t: Ticket,
    actor: User | None,
    who,
    kind: str,
    title: str,
    body: str = "",
    prefix: str = "",
) -> None:
    """In-app and email (the send_emails job) to these people, never to whoever did it nor to anyone no longer
    active. `title` gets the ticket's number and name in front."""
    people = set(who) - {actor.id if actor else None, None}
    if people:
        # active, and able to open the tickets area (modules.ini "admin" = admins only)
        users = (await db.scalars(select(User).where(User.id.in_(people), User.status == "active"))).all()
        people = {u.id for u in users if visible(u, "tickets")}
    if people:
        notification_service.notify(
            db, people, kind, f"{prefix}{t.number} {bell_name(t)}: {title}"[:200], body[:500], link(t.id)
        )


REPORT_BELL = "Sent with Report a problem. Open the ticket to read it."


# ---------- Work that used to make tasks (order board steps, a lead's to-do, a task given to someone) ----------
# Tasks & Track is the ticket list now: this work raises tickets instead. page_path names where it came from
# (the board's step or the lead), so a board can find its own tickets again.
def board_path(code: str, step: int | None = None) -> str:
    """A board's step tickets: "/employee/order-boards/B-1?step=7" (the step's id: positions move when steps are
    added or removed). Without a step, the prefix of all of them."""
    return f"/employee/order-boards/{code}?step=" + ("" if step is None else str(step))


async def work_ticket(
    db: AsyncSession,
    user: User | None,
    *,
    title: str,
    description: str,
    assignee_ids,
    source: str,
    page_path: str,
) -> dict | None:
    """A ticket for work, inside the caller's transaction. Least urgent severity that is not P1, type "Task" (else
    the first type), the first project. None if the super admin left a list empty: the work itself never fails."""
    s = await ticket_settings_service.get_settings(db, share=True)
    if not (s["severities"] and s["types"] and s["projects"] and s["statuses"]):
        return None
    sev = [x for x in s["severities"] if not x.get("p1")] or s["severities"]
    types = [x["key"] for x in s["types"]]
    want = list(dict.fromkeys(assignee_ids))
    active = (
        set(await db.scalars(select(User.id).where(User.id.in_(want), User.status == "active")))
        if want
        else set()
    )
    return await create_ticket(
        db,
        user,
        title=" ".join(title.split())[:200] or "Task",
        description=description,
        severity=sev[-1]["key"],
        kind="Task" if "Task" in types else types[0],
        project=s["projects"][0]["key"],
        assignee_ids=[i for i in want if i in active],  # someone who left is skipped: the work never fails
        source=source,
        page_path=page_path[:300],
        commit=False,
    )


async def work_people(
    db: AsyncSession, user: User, path: str, why: str, *, add=(), remove=(), close: bool = False, prefix=False
) -> int:
    """A board's open tickets at `path` (or starting with it, prefix=True): people added or taken off, or all
    closed (the first finished status). Inside the caller's transaction. Returns how many tickets changed."""
    s = await ticket_settings_service.get_settings(db, share=True)
    done = _done_keys(s)
    q = select(Ticket).where(
        Ticket.source == "board", Ticket.deleted_at.is_(None), Ticket.status.not_in(done)
    )
    q = q.where(Ticket.page_path.startswith(path, autoescape=True) if prefix else Ticket.page_path == path)
    tickets = (await db.scalars(q.order_by(Ticket.id).with_for_update())).all()  # id order: never deadlocks
    now, changed = datetime.now(timezone.utc), 0
    for t in tickets:
        people = await _assignee_ids(db, t.id)
        if close and done:
            e = TicketEvent(
                ticket_id=t.id,
                actor_id=user.id,
                kind="status",
                detail={"from": t.status, "to": done[0]},
                reason=why,
            )
            was, t.status, t.done_at, t.updated_at = t.status, done[0], now, now
            left_first(t, was, s, now)
            ended = end_pause(t, e, s)
            db.add(e)
            if ended:  # the time on hold is given back (the deadline it is judged against moves on)
                from app.services import ticket_sla_service  # here: it imports this module

                await ticket_sla_service.set_clock(db, t, s)
            changed += 1
            continue
        live = set(await db.scalars(select(User.id).where(User.id.in_(list(add)), User.status == "active")))
        adding = [i for i in add if i in live and i not in people]
        removing = [i for i in remove if i in people]
        if not (adding or removing):
            continue
        for uid in adding:
            db.add(TicketAssignee(ticket_id=t.id, user_id=uid, assigned_by=user.id))
        if removing:
            await db.execute(
                TicketAssignee.__table__.delete().where(
                    TicketAssignee.ticket_id == t.id, TicketAssignee.user_id.in_(removing)
                )
            )
        db.add(
            TicketEvent(
                ticket_id=t.id,
                actor_id=user.id,
                kind="assignees",
                detail={"added": adding, "removed": removing},
                reason=why,
            )
        )
        t.updated_at = now
        await tell(
            db, t, user, adding, "ticket.assigned", f"{user.name} assigned it to you", why, s["prefix"]
        )
        changed += 1
    return changed


def bell_name(t: Ticket) -> str:
    """The ticket's name in a bell or email. A report may hold a customer's details: only "Report a problem"."""
    return "Report a problem" if t.source == "report" else t.title


def bell_text(t: Ticket) -> str:
    """The ticket's text in a bell or email (none for a report, see bell_name)."""
    return REPORT_BELL if t.source == "report" else t.description


async def raise_report(db: AsyncSession, user: User, *, title: str, description: str, page_path: str) -> dict:
    """Report a problem (header button): a ticket with the values the super admin set (Ticket settings > Report a
    problem), given to their people. It must never fail because of the settings: someone who left is skipped, a
    value no longer in its list falls back to the list's first, and with nobody to give it to the admins are told
    (as they were for complaints)."""
    s = await ticket_settings_service.get_settings(db)
    rep = s["report"]

    def pick(field: str, name: str) -> str:
        keys = [x["key"] for x in s[name]]
        return rep[field] if rep[field] in keys or not keys else keys[0]

    want = list(dict.fromkeys(rep["assignee_ids"]))
    active = (
        set((await db.scalars(select(User.id).where(User.id.in_(want), User.status == "active"))).all())
        if want
        else set()
    )
    people = [i for i in want if i in active]
    t = await create_ticket(
        db,
        user,
        title=title,
        description=description,
        severity=pick("severity", "severities"),
        kind=pick("kind", "types"),
        project=pick("project", "projects"),
        assignee_ids=people,
        source="report",
        page_path=page_path,
    )
    from app.services import ticket_sla_service  # here: it imports this module

    # Who actually hears about it (create_ticket tells only people who can open tickets, never the reporter):
    # nobody -> the admins
    heard = {u.id for u in await ticket_sla_service._can_open_tickets(db, people)} - {user.id}
    if not heard:  # as complaints did: everyone who approves staff (staff.approve), and the admins
        approvers = set(await notification_service.users_with(db, "staff.approve"))
        admins = await ticket_sla_service._can_open_tickets(
            db, approvers | set(await ticket_sla_service._admins(db))
        )
        who = {u.id for u in admins} - {user.id}
        if who:
            notification_service.notify(
                db,
                who,
                "ticket.report",
                f"Report a problem: {t['label']}"[:200],
                REPORT_BELL,
                link(t["id"]),
            )
            await db.commit()
    return t


async def close_work(db: AsyncSession, user: User | None, ticket_id: int, why: str) -> bool:
    """A work ticket whose work is over (a batch with every record worked): moved to the first finished status.
    Inside the caller's transaction. False if it is already finished, deleted, or there is no finished status."""
    s = await ticket_settings_service.get_settings(db, share=True)
    done = _done_keys(s)
    t = await db.scalar(
        select(Ticket).where(Ticket.id == ticket_id, Ticket.deleted_at.is_(None)).with_for_update()
    )
    if t is None or not done or t.status in done:
        return False
    now = datetime.now(timezone.utc)
    e = TicketEvent(
        ticket_id=t.id,
        actor_id=user.id if user else None,
        kind="status",
        detail={"from": t.status, "to": done[0]} | ({} if user else {"system": True}),
        reason=why,
    )
    was, t.status, t.done_at, t.updated_at = t.status, done[0], now, now
    left_first(t, was, s, now)
    ended = end_pause(t, e, s)
    db.add(e)
    if ended:  # the time on hold is given back (the deadline it is judged against moves on)
        from app.services import ticket_sla_service  # here: it imports this module

        await ticket_sla_service.set_clock(db, t, s)
    return True
