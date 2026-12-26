"""Tickets: the shared parts (checks, the rows the list and panel show, raise a ticket, telling people).

Everyone logged in sees every ticket and may work on it. Status, severity, type and project are keys from the super
admin's lists (ticket_settings_service). SLA hours count every hour: response is due `respond_hours` after the ticket
was raised (met by a status change, or by the first comment of someone other than the raiser), resolution
`resolve_hours` after (met when it reaches a "done" status; paused On hold: ticket_pause_service).

Every change asks "Why?": the reason is saved with the change in ticket_events (the Activity tab).
The rest lives next to this file: the list (ticket_list_service), changing a ticket (ticket_change_service) and the
tickets other work raises (ticket_work_service).
"""

from datetime import datetime, timedelta

from sqlalchemy import case, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.models.ticket import Ticket, TicketAssignee, TicketEvent
from app.models.user import User
from app.services import audit_service, notification_service, ticket_pause_service, ticket_settings_service


def words(text: str) -> int:
    return len(text.split())


def title_ok(v: str) -> str:
    need = cfg().tickets.min_title_words
    if words(v) < need:
        raise ValueError(f"Write at least {need} words in the title.")
    return v


def description_ok(v: str) -> str:
    need = cfg().tickets.min_description_words
    if words(v) < need:
        raise ValueError(f"Write at least {need} words in the description.")
    if len(v) > cfg().tickets.body_max:
        raise ValueError(f"Keep the description under {cfg().tickets.body_max} characters.")
    return v


def _keys(settings: dict, name: str) -> list[str]:
    return [x["key"] for x in settings[name]]


def _done_keys(settings: dict) -> list[str]:
    return [x["key"] for x in settings["statuses"] if x.get("done")]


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
        raise AppError(422, "bad_assignee", "Pick people from the active staff list.", {"ids": missing})
    return want


async def member_ids(db: AsyncSession, ticket_id: int) -> list[int]:
    """Everyone linked to the ticket (its members, the assignee among them), oldest first."""
    return list(
        (
            await db.scalars(
                select(TicketAssignee.user_id)
                .where(TicketAssignee.ticket_id == ticket_id)
                .order_by(TicketAssignee.assigned_at, TicketAssignee.user_id)
            )
        ).all()
    )


def members_job():
    """SQL: the ticket (in the outer query) never had an assignee and has an active member, like Report a problem.
    Auto-assign leaves it alone: it is its members' job, they get its reminders and late alerts. A ticket someone
    unassigned (an `assignee` event) is handed out as before, its members stay (decided 17 Dec)."""
    member = (
        select(TicketAssignee.user_id)
        .join(User, User.id == TicketAssignee.user_id)
        .where(TicketAssignee.ticket_id == Ticket.id, User.status == "active")
        .exists()
    )
    had_one = (
        select(TicketEvent.id)
        .where(TicketEvent.ticket_id == Ticket.id, TicketEvent.kind == "assignee")
        .exists()
    )
    return member & ~had_one


async def on_it(db: AsyncSession, t: Ticket) -> list[int]:
    """Who works on the ticket, for due reminders and late alerts: its assignee if still active, else its active
    members (a ticket with no assignee, like Report a problem, is the members' job; decided 17 Dec)."""
    if t.assignee_id is not None and await db.scalar(
        select(User.id).where(User.id == t.assignee_id, User.status == "active")
    ):
        return [t.assignee_id]
    people = await member_ids(db, t.id)
    ok = (
        set(await db.scalars(select(User.id).where(User.id.in_(people), User.status == "active")))
        if people
        else set()
    )
    return [i for i in people if i in ok]


def _check_item(settings: dict, name: str, value: str, label: str) -> str:
    if value not in _keys(settings, name):
        raise AppError(422, f"bad_{label}", f"Pick a {label} from the list.", {"value": value})
    return value


async def _out(db: AsyncSession, tickets: list[Ticket], settings: dict) -> list[dict]:
    """The rows the list shows, with the assignee, the members and the SLA due times worked out."""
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
    raisers = {t.created_by for t in tickets if t.created_by} | {
        t.assignee_id for t in tickets if t.assignee_id
    }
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
    prefix, pausing = settings["prefix"], ticket_pause_service.pause_keys(settings)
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
                "on_hold": t.status in pausing,  # the screens show its response as met meanwhile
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
                "assignee": {"id": t.assignee_id, "name": names.get(t.assignee_id, "")}
                if t.assignee_id
                else None,
                "members": people.get(t.id, []),
                "first_response_at": t.first_response_at,
                "done_at": t.done_at,
                "response_due": t.created_at + timedelta(hours=r_h) if r_h is not None else None,
                "resolution_due": (t.sla_from or t.created_at)
                + timedelta(hours=s_h)
                + ticket_pause_service.paused_for(t)
                if s_h is not None
                else None,
            }
        )
    return out


def _due(settings: dict, which: str, now: datetime):
    """The start + this severity's SLA hours, as SQL (for sorting and the breached count). The resolution clock
    starts at sla_from (moved on reopen or a stricter severity), the response clock at created_at."""
    hours = _hours(settings, which)
    start = ticket_pause_service.resolve_start(now) if which == "resolve_hours" else Ticket.created_at
    if not hours:
        return start
    return case(
        *[(Ticket.severity == k, start + timedelta(hours=h)) for k, h in hours.items()],
        else_=literal(None),
    )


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
    assignee_id: int | None = None,
    member_ids: list[int] | None = None,
    parent_id: int | None = None,
    source: str = "portal",
    page_path: str | None = None,
    commit: bool = True,
) -> dict:
    """Raises a ticket in the first status of the list. The assignee is optional (none = it waits in the queue);
    members are optional too (the assignee is always one of them).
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
    people = await _active_ids(db, ([assignee_id] if assignee_id else []) + list(member_ids or []))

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
        assignee_id=assignee_id or None,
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
            detail={
                "assignee": assignee_id or None,
                "members": people,
                "parent_id": parent_id,
                "source": source,
            }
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
        after={"title": t.title, "assignee": assignee_id or None, "members": people},
    )
    await db.refresh(t, ["number"])  # made by the database at the insert
    # A report may hold a customer's details: its bell and email carry no text (open the ticket to read it)
    if assignee_id:
        await tell(
            db, t, user, [assignee_id], "ticket.assigned", "assigned to you", bell_text(t), settings["prefix"]
        )
    others = [i for i in people if i != assignee_id]
    await tell(
        db, t, user, others, "ticket.assigned", "added you as a member", bell_text(t), settings["prefix"]
    )
    from app.services import ticket_sla_service  # here: it imports this module

    if t.severity in ticket_sla_service.p1_keys(settings):
        await ticket_sla_service.p1_alert(db, t, user, settings)
    if not commit:
        return {"id": t.id, "number": t.number}
    await db.commit()
    await db.refresh(t)
    return (await _out(db, [t], settings))[0]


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


def bell_name(t: Ticket) -> str:
    """The ticket's name in a bell or email. A report may hold a customer's details: only "Report a problem"."""
    return "Report a problem" if t.source == "report" else t.title


def bell_text(t: Ticket) -> str:
    """The ticket's text in a bell or email (none for a report, see bell_name)."""
    return REPORT_BELL if t.source == "report" else t.description
