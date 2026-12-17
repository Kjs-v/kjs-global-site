"""Tickets that other work raises and closes: order board steps, a lead's to-do, a task given to someone, a batch
of records, and Report a problem (the header button)."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ticket import Ticket, TicketAssignee, TicketEvent
from app.models.user import User
from app.services import notification_service, ticket_pause_service, ticket_settings_service
from app.services.ticket_service import REPORT_BELL, _done_keys, create_ticket, link, member_ids, tell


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
    the first type), the first project. The first active person is the assignee, the rest members. None if the
    super admin left a list empty: the work itself never fails."""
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
        # someone who left is skipped: the work never fails
        assignee_id=next((i for i in want if i in active), None),
        member_ids=[i for i in want if i in active],
        source=source,
        page_path=page_path[:300],
        commit=False,
    )


async def work_people(
    db: AsyncSession,
    user: User,
    path: str,
    why: str,
    *,
    add=(),
    remove=(),
    close: bool = False,
    prefix=False,
    heads=(),
) -> int:
    """A board's open tickets at `path` (or starting with it, prefix=True): people added or taken off, or all
    closed (the first finished status). Added people become members. A ticket whose assignee is taken off or has
    left gets a new one from the step's people: the step's first active head (`heads`, in order) still on it, else
    the first active person still on it (decided 17 Dec: the step's people keep the work). A ticket that already
    had no assignee (someone unassigned it on purpose) gets one only when people are added, as before. Inside the
    caller's transaction. Returns how many tickets changed."""
    s = await ticket_settings_service.get_settings(db, share=True)
    done = _done_keys(s)
    q = select(Ticket).where(
        Ticket.source == "board", Ticket.deleted_at.is_(None), Ticket.status.not_in(done)
    )
    q = q.where(Ticket.page_path.startswith(path, autoescape=True) if prefix else Ticket.page_path == path)
    tickets = (await db.scalars(q.order_by(Ticket.id).with_for_update())).all()  # id order: never deadlocks
    now, changed = datetime.now(timezone.utc), 0
    for t in tickets:
        people = await member_ids(db, t.id)
        if close and done:
            row = TicketEvent(
                ticket_id=t.id,
                actor_id=user.id,
                kind="status",
                detail={"from": t.status, "to": done[0]},
                reason=why,
            )
            await ticket_pause_service.close(db, t, row, s, now)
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
                kind="members",
                detail={"added": adding, "removed": removing},
                reason=why,
            )
        )
        was = t.assignee_id
        stay = [i for i in people if i not in removing] + adding  # members order (by assigned), then the new
        ok = set(await db.scalars(select(User.id).where(User.id.in_(stay), User.status == "active")))
        if was in removing or (was is not None and was not in ok):
            t.assignee_id = None  # taken off the step, or left: the step's people get it below
        if t.assignee_id is None and (was is not None or adding):
            t.assignee_id = next((i for i in [*heads, *stay] if i in ok and i in stay), None)
        if t.assignee_id != was:
            db.add(
                TicketEvent(
                    ticket_id=t.id,
                    actor_id=user.id,
                    kind="assignee",
                    detail={"from": was, "to": t.assignee_id},
                    reason=why,
                )
            )
        t.updated_at = now
        mine = [t.assignee_id] if t.assignee_id is not None and t.assignee_id != was else []
        await tell(db, t, user, mine, "ticket.assigned", f"{user.name} assigned it to you", why, s["prefix"])
        await tell(
            db,
            t,
            user,
            [i for i in adding if i not in mine],
            "ticket.assigned",
            f"{user.name} added you as a member",
            why,
            s["prefix"],
        )
        changed += 1
    return changed


async def raise_report(db: AsyncSession, user: User, *, title: str, description: str, page_path: str) -> dict:
    """Report a problem (header button): a ticket with the values the super admin set (Ticket settings > Report a
    problem), with their people as members and no assignee (decided 17 Dec: someone takes it). It must never fail because of the settings: someone who left is skipped, a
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
        member_ids=people,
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
    row = TicketEvent(
        ticket_id=t.id,
        actor_id=user.id if user else None,
        kind="status",
        detail={"from": t.status, "to": done[0]} | ({} if user else {"system": True}),
        reason=why,
    )
    await ticket_pause_service.close(db, t, row, s, now)
    return True
