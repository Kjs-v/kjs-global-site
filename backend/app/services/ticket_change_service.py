"""Tickets: change one (Assign to me, edit with a reason, reopen rules), delete, and its Activity tab.

One assignee at a time (Ticket.assignee_id, or none); everyone linked to the ticket is a member (TicketAssignee
rows, the assignee among them). A new assignee becomes a member; the one before stays a member. Taking someone off
the members who is the assignee leaves the ticket unassigned.

Assigning people or changing severity, type or project is not a response to the ticket: only a status change
(ticket_pause_service.left_first) or someone else's comment (ticket_comment_service) meets the response SLA.
"""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.ticket import Ticket, TicketAssignee, TicketEvent
from app.models.user import User
from app.services import audit_service, ticket_pause_service, ticket_settings_service
from app.services.ticket_service import (
    _active_ids,
    _check_item,
    _done_keys,
    check_reason,
    get_ticket,
    member_ids,
    one,
    tell,
)


async def take(db: AsyncSession, user: User, ticket_id: int, reason: str) -> dict:
    """Makes me the assignee (the one before stays a member). Taking a ticket that is already mine changes nothing."""
    why = check_reason(reason)
    t = await get_ticket(
        db, ticket_id, lock=True
    )  # same lock as update_ticket: two clicks at once go one by one
    if t.status in _done_keys(await ticket_settings_service.get_settings(db)):
        raise AppError(409, "ticket_done", "This ticket is already done. Reopen it first.")
    if t.assignee_id == user.id:
        return await one(db, t.id)
    before = t.assignee_id
    await add_members(db, t.id, [user.id], user.id)
    t.assignee_id = user.id
    db.add(
        TicketEvent(
            ticket_id=t.id,
            actor_id=user.id,
            kind="assignee",
            detail={"from": before, "to": user.id},
            reason=why,
        )
    )
    t.updated_at = datetime.now(timezone.utc)
    audit_service.record(
        db,
        actor=user,
        action="ticket.take",
        entity_type="ticket",
        entity_id=t.id,
        before={"assignee": before},
        after={"assignee": user.id, "reason": why},
    )
    prefix = (await ticket_settings_service.get_settings(db))["prefix"]
    await tell(db, t, user, {t.created_by, before}, "ticket.updated", f"{user.name} took it", why, prefix)
    await db.commit()
    return await one(db, t.id)


async def add_members(db: AsyncSession, ticket_id: int, ids, by: int | None) -> list[int]:
    """Member rows for these people (someone already on it is skipped: two saves at once add one row). The ones
    really added."""
    added = []
    for uid in dict.fromkeys(ids):
        row = await db.scalar(
            pg_insert(TicketAssignee)
            .values(ticket_id=ticket_id, user_id=uid, assigned_by=by)
            .on_conflict_do_nothing(index_elements=["ticket_id", "user_id"])
            .returning(TicketAssignee.user_id)
        )
        if row is not None:
            added.append(uid)
    return added


FIELDS = ("title", "description", "status", "severity", "kind", "project", "sub_project", "escalated")


def _snapshot(t: Ticket, people: list[int]) -> dict:
    return {f: getattr(t, f) for f in FIELDS} | {"assignee": t.assignee_id, "members": sorted(people)}


_UNSET = object()  # "assignee" not sent: leave it (None means: unassign)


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
    assignee=_UNSET,
    add: list[int] | None = None,
    remove: list[int] | None = None,
) -> dict:
    """Changes any of FIELDS, the assignee (a person id, None = unassign, not given = leave it) and the members
    (add / remove) in one go, with one reason. Each changed field becomes one Activity
    row (from -> to, with the reason) and the whole change one audit row, in the same transaction.
    The row is locked while it changes, so two people saving at once are applied one after the other."""
    why = check_reason(reason)
    settings = await ticket_settings_service.get_settings(db, share=True)
    t = await get_ticket(db, ticket_id, lock=True)
    people = await member_ids(db, t.id)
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

    new_assignee = t.assignee_id
    if assignee is not _UNSET:
        new_assignee = (await _active_ids(db, [assignee]))[0] if assignee else None
    wanted = ([new_assignee] if new_assignee and new_assignee != t.assignee_id else []) + list(add or [])
    adding = [i for i in await _active_ids(db, wanted) if i not in people]
    # Someone made the assignee in this same save is not taken off by it; taking off the assignee (the one it has, or
    # the one it keeps) leaves the ticket unassigned
    picked = new_assignee if assignee is not _UNSET else None
    removing = [i for i in dict.fromkeys(remove or []) if i in people and i not in adding and i != picked]
    if new_assignee in removing:
        new_assignee = None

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
    if new_assignee != t.assignee_id:
        events.append(
            TicketEvent(
                ticket_id=t.id,
                actor_id=user.id,
                kind="assignee",
                detail={"from": t.assignee_id, "to": new_assignee},
                reason=why,
            )
        )
        t.assignee_id = new_assignee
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
                kind="members",
                detail={"added": adding, "removed": removing},
                reason=why,
            )
        )
    if not events:
        raise AppError(422, "nothing_changed", "Nothing changed.")
    ticket_pause_service.on_change(t, before, events, settings, now)
    for e in events:
        db.add(e)
    t.updated_at = now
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
    await ticket_pause_service.start_pause(db, t, before, settings, now)

    p1 = ticket_sla_service.p1_keys(settings)
    # Becoming an open P1 (raised to P1 while open, or reopened as P1) alerts once per incident (see p1_sent)
    became_open_p1 = t.severity in p1 and t.status not in done
    moved_in = before["severity"] not in p1 or before["status"] in done
    if became_open_p1 and moved_in and not await ticket_sla_service.p1_sent(db, t, done, p1):
        await ticket_sla_service.p1_alert(db, t, user, settings)
    heard = set()
    if t.assignee_id and t.assignee_id != before["assignee"]:
        await tell(db, t, user, [t.assignee_id], "ticket.assigned", f"{user.name} assigned it to you", why, p)
        heard.add(t.assignee_id)
    newcomers = [i for i in adding if i not in heard]
    await tell(db, t, user, newcomers, "ticket.assigned", f"{user.name} added you as a member", why, p)
    heard |= set(newcomers)
    if (
        before["status"] != t.status
    ):  # the raiser and the people on it (assignee + members) hear about a new status
        told = (
            {t.created_by, t.assignee_id} | set(after["members"])
        ) - heard  # the newly added already heard
        await tell(db, t, user, told, "ticket.updated", f"{user.name} moved it to {t.status}", why, p)
    await db.commit()
    return await one(db, t.id)


PEOPLE_KINDS = ("assignees", "members")  # "assignees": Activity rows from before one assignee (17 Dec)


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

    def people_in(e: TicketEvent) -> list:
        d = e.detail or {}
        if e.kind in PEOPLE_KINDS:
            return [i for i in d.get("added", []) + d.get("removed", []) if isinstance(i, int)]
        if e.kind == "assignee":
            return [i for i in (d.get("from"), d.get("to")) if isinstance(i, int)]
        return []

    ids = {i for e, _ in rows for i in people_in(e)}
    names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(ids)))).all()) if ids else {}
    return [
        {
            "id": e.id,
            "kind": e.kind,
            "detail": e.detail or {},
            "reason": e.reason,
            "actor": {"id": e.actor_id, "name": name or ""} if e.actor_id else None,
            "names": {str(i): names.get(i, "") for i in people_in(e)},
            "created_at": e.created_at,
        }
        for e, name in rows
    ]
