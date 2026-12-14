"""Tickets, step 6: the P1 alert, auto-assign and escalation (the ticket_watch job).

- P1 alert: a ticket raised with a P1 severity (or moved to one) tells, at once, every admin and super admin plus
  the extra people the super admin picked in the settings (p1_alert_user_ids); bell and email.
- Auto-assign (settings.auto_assign): an open ticket nobody has had for `after_minutes` goes to the active person
  with the fewest open tickets (everyone who can open tickets; ties: the lowest id). Outside job hours and on
  Sundays only P1 tickets are auto-assigned.
- Escalation: an open ticket past its resolution time is marked escalated once, and the managers of its assignees
  (of the raiser when nobody has it) and the assignees are told; when that is nobody, the admins.
SLA counts every hour (no working-hours calendar). Each action is an Activity row by "System" with its reason.
"""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.modules import visible
from app.jobs.runner import in_job_hours, job
from app.models.calendar import Holiday
from app.models.ticket import Ticket, TicketAssignee, TicketEvent
from app.models.user import User
from app.services import audit_service, notification_service, ticket_service, ticket_settings_service

ROBOT_REASON_ASSIGN = "Nobody took it for {m} minutes: given to the person with the fewest open tickets"
ROBOT_REASON_ESCALATE = "Past its resolution time ({h} h)"


def p1_keys(settings: dict) -> set[str]:
    return {s["key"] for s in settings["severities"] if s.get("p1")}


async def _can_open_tickets(db: AsyncSession, ids) -> list[User]:
    if not ids:
        return []
    users = (await db.scalars(select(User).where(User.id.in_(set(ids)), User.status == "active"))).all()
    return [u for u in users if visible(u, "tickets")]


async def _admins(db: AsyncSession) -> list[int]:
    return list(
        (await db.scalars(select(User.id).where(User.role == "admin", User.status == "active"))).all()
    )


async def p1_sent(db: AsyncSession, t: Ticket, done: list[str], p1: set[str]) -> bool:
    """A P1 alert already went out for this ticket's current incident.

    One alert per incident: relabelling Critical -> High -> Critical while open does not alert again, nor does
    reopening a ticket that was P1 when it was closed (if its severity did not change while closed). Reopening one
    that was not P1 when closed, or whose severity changed while closed, starts a new incident.
    Replays the ticket's status and severity rows (this change's rows are already flushed)."""
    rows = (
        await db.scalars(
            select(TicketEvent)
            .where(TicketEvent.ticket_id == t.id, TicketEvent.kind.in_(("status", "severity")))
            .order_by(TicketEvent.id)
        )
    ).all()
    first = {}
    for e in rows:
        first.setdefault(e.kind, (e.detail or {}).get("from"))
    status, severity = first.get("status", t.status), first.get("severity", t.severity)
    start = t.created_at
    p1_at_close, changed_while_closed = False, False
    for e in rows:
        to = (e.detail or {}).get("to")
        if e.kind == "severity":
            if status in done:
                changed_while_closed = True
            severity = to
            continue
        was_done, status = status in done, to
        if not was_done and status in done:
            p1_at_close, changed_while_closed = severity in p1, False
        elif was_done and status not in done and not (p1_at_close and not changed_while_closed):
            start = e.created_at
    # The alert is a System Activity row (it stays even when nobody could get it, or a person who got it is deleted)
    q = select(TicketEvent.id).where(
        TicketEvent.ticket_id == t.id, TicketEvent.kind == "p1_alert", TicketEvent.created_at >= start
    )
    return await db.scalar(q.limit(1)) is not None


async def p1_alert(db: AsyncSession, t: Ticket, actor: User | None, settings: dict) -> None:
    """Adds the P1 bells (with email) and its System Activity row to the current transaction. The caller commits."""
    db.add(TicketEvent(ticket_id=t.id, actor_id=None, kind="p1_alert", detail={"system": True}, reason=None))
    # Every admin and super admin, plus the extra people the super admin picked (ids only: true is not user 1)
    # user ids only: true is not user 1, and a huge number must not break raising the ticket
    picked = [
        i
        for i in settings.get("p1_alert_user_ids") or []
        if isinstance(i, int) and not isinstance(i, bool) and 0 < i < 2**31
    ]
    people = await _can_open_tickets(db, set(await _admins(db)) | set(picked))
    who = {u.id for u in people} - ({actor.id} if actor else set())
    if who:
        notification_service.notify(
            db,
            who,
            "ticket.p1",
            f"P1 {settings['prefix']}{t.number}: {ticket_service.bell_name(t)}"[:200],
            f"{t.severity} · {t.project}. {ticket_service.bell_text(t)}"[:500],
            ticket_service.link(t.id),
        )


async def _working_now(db: AsyncSession) -> bool:
    """Job hours on a working day (Monday to Saturday, not a holiday), in IST."""
    if not in_job_hours():
        return False
    today = datetime.now(ZoneInfo(cfg().app.timezone)).date()
    return await db.scalar(select(Holiday.id).where(Holiday.day == today)) is None


async def _removed_from(db: AsyncSession, ticket_id: int) -> set[int]:
    rows = await db.scalars(
        select(TicketEvent.detail).where(TicketEvent.ticket_id == ticket_id, TicketEvent.kind == "assignees")
    )
    return {i for d in rows.all() for i in (d or {}).get("removed", []) if isinstance(i, int)}


async def _open_counts(db: AsyncSession, done: list[str]) -> dict[int, int]:
    q = (
        select(TicketAssignee.user_id, func.count())
        .join(Ticket, Ticket.id == TicketAssignee.ticket_id)
        .where(Ticket.deleted_at.is_(None))
        .group_by(TicketAssignee.user_id)
    )
    if done:
        q = q.where(Ticket.status.not_in(done))
    return dict((await db.execute(q)).all())


async def auto_assign(db: AsyncSession, settings: dict, now: datetime) -> int:
    rule = settings["auto_assign"]
    if rule.get("enabled") is not True:  # only a real true: "yes" in a broken row is not on
        return 0
    minutes = rule.get("after_minutes")
    if not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= 10080:
        minutes = 30  # a broken value in the settings row: the starting value
    done = ticket_service._done_keys(settings)
    since = now - timedelta(minutes=minutes)
    # Only active assignees count: a ticket whose people all left is waiting for someone too
    has_people = (
        select(TicketAssignee.ticket_id)
        .join(User, User.id == TicketAssignee.user_id)
        .where(TicketAssignee.ticket_id == Ticket.id, User.status == "active")
        .exists()
    )
    # The last time it lost its last assignee counts like the time it was raised
    last_change = (
        select(func.max(TicketEvent.created_at))
        # (and a reopen: a ticket reopened after days waits its minutes again before it is handed out)
        .where(
            TicketEvent.ticket_id == Ticket.id,
            or_(
                TicketEvent.kind == "assignees",
                (TicketEvent.kind == "status") & TicketEvent.detail["from"].astext.in_(done or [""]),
            ),
        )
        .scalar_subquery()
    )
    q = select(Ticket).where(
        Ticket.deleted_at.is_(None),
        ~has_people,
        Ticket.created_at <= since,
        func.coalesce(last_change, Ticket.created_at) <= since,
    )
    if done:
        q = q.where(Ticket.status.not_in(done))
    night = not await _working_now(db)
    if night:  # night, Sundays and holidays: only P1
        keys = p1_keys(settings)
        if not keys:
            return 0
        q = q.where(Ticket.severity.in_(keys))
    # Ids only, without locks: a wide batch (tickets nobody can take are skipped and must not block newer ones);
    # each ticket is locked on its own below, skipping one someone is saving right now
    ids = (await db.scalars(q.with_only_columns(Ticket.id).order_by(Ticket.created_at))).all()
    if not ids:
        return 0
    staff = await _can_open_tickets(
        db,
        # not is_available: that switch is about receiving leads, not tickets
        (await db.scalars(select(User.id).where(User.status == "active"))).all(),
    )
    if not staff:
        return 0
    load = await _open_counts(db, done)
    given = 0
    for tid in ids:
        if given >= 100:
            break
        t = await db.scalar(select(Ticket).where(Ticket.id == tid).with_for_update(skip_locked=True))
        if t is None or t.deleted_at is not None or (done and t.status in done):
            continue
        if night and t.severity not in p1_keys(settings):  # lowered since the first read
            continue
        # Someone took it while we waited for the lock (the EXISTS above was read before): leave it
        if await db.scalar(
            select(TicketAssignee.user_id)
            .join(User, User.id == TicketAssignee.user_id)
            .where(TicketAssignee.ticket_id == t.id, User.status == "active")
            .limit(1)
        ):
            continue
        # Never back to someone who took themselves (or was taken) off this ticket
        off = await _removed_from(db, t.id)
        pool = [u for u in staff if u.id not in off]
        # Not back to the person who asked for help, unless nobody else is left
        pool = [u for u in pool if u.id != t.created_by] or pool
        if not pool:
            continue
        person = min(pool, key=lambda u: (load.get(u.id, 0), u.id))
        audit_service.record(
            db,
            actor=None,
            action="ticket.auto_assign",
            entity_type="ticket",
            entity_id=t.id,
            after={"assignee": person.id},
        )
        added = await db.scalar(
            pg_insert(TicketAssignee)
            .values(ticket_id=t.id, user_id=person.id, assigned_by=None)
            .on_conflict_do_nothing(index_elements=["ticket_id", "user_id"])
            .returning(TicketAssignee.user_id)
        )
        if added is None:  # already on it: one bad row must never undo the whole run
            continue
        why = ROBOT_REASON_ASSIGN.format(m=minutes)
        db.add(
            TicketEvent(
                ticket_id=t.id,
                actor_id=None,
                kind="assignees",
                detail={"added": [person.id], "removed": [], "system": True},
                reason=why,
            )
        )
        t.updated_at = now
        load[person.id] = load.get(person.id, 0) + 1
        notification_service.notify(
            db,
            {person.id},
            "ticket.assigned",
            f"{settings['prefix']}{t.number} {ticket_service.bell_name(t)}: given to you (nobody took it)"[
                :200
            ],
            ticket_service.bell_text(t)[:500],
            ticket_service.link(t.id),
        )
        given += 1
    return given


def clock(
    created_at: datetime, status: str, severity: str, rows: list, hours: dict, done: list[str]
) -> tuple[datetime | None, datetime]:
    """(deadline, anchor) of a ticket from its status and severity rows, oldest first.

    The clock starts when the ticket is raised and again when it is reopened. The deadline for the current severity
    counts from the first moment since then that the ticket was at least that urgent: raising Medium to Critical
    late starts a fresh 4 h, but lowering a late Critical to High and back to Critical buys no time. Becoming more
    urgent never gives more time: the deadline is the earlier of the old one and the raise + the new hours (a Low
    ticket raised to High just before it is late stays due when it was). A severity with no resolve time has no
    deadline. The anchor (deadline - the hours) is what sla_from saves; an escalation before it belongs to an
    earlier deadline.

    A finished pause gives its time back: the row that ends it carries detail.paused_since (a status row leaving On
    hold, or a severity row changed while on hold, which ends the pause and starts a new one at that moment). The
    deadline and every moment before the pause move on by its length. A pause still going on is not in the rows:
    the caller adds it (ticket_service.paused_for)."""
    start = created_at
    seen = [(created_at, severity)]

    def fresh() -> datetime | None:
        if severity not in hours:
            return None
        h = hours[severity]
        return min(at for at, s in seen if s in hours and hours[s] <= h) + timedelta(hours=h)

    deadline = fresh()
    for kind, detail, at in rows:
        to = (detail or {}).get("to")
        since = _paused_since(detail)
        if since is not None and since < at:  # first the pause this row ends, then the row itself
            gap = at - since
            seen = [(a + gap if a < since else at, s) for a, s in seen]
            start = start + gap if start < since else start
            if deadline is not None:
                moved = fresh()
                deadline = min(deadline + gap, moved) if moved is not None else deadline + gap
        if kind == "severity":
            was, was_deadline = severity, deadline
            severity = to
            seen.append((at, severity))
            deadline = fresh()
            stricter = was in hours and severity in hours and hours[severity] < hours[was]
            if stricter and deadline and was_deadline:
                deadline = min(deadline, was_deadline)
        elif kind == "status":
            reopened = status in done and to not in done
            status = to
            if reopened:
                start, seen = at, [(at, severity)]
                deadline = fresh()
    if deadline is None:
        return None, start
    return deadline, deadline - timedelta(hours=hours[severity])


def _paused_since(detail) -> datetime | None:
    """When the pause this status row ends began (None: the row ends no pause, or the value is unreadable)."""
    v = (detail or {}).get("paused_since") if isinstance(detail, dict) else None
    try:
        at = datetime.fromisoformat(v) if isinstance(v, str) else None
    except ValueError:
        return None
    return at if at is not None and at.tzinfo is not None else None


async def _clock_rows(db: AsyncSession, ids: list[int]) -> dict[int, list]:
    rows: dict[int, list] = {}
    q = (
        select(TicketEvent)
        .where(TicketEvent.ticket_id.in_(ids), TicketEvent.kind.in_(("status", "severity", "escalated")))
        .order_by(TicketEvent.id)
    )
    for e in (await db.scalars(q)).all():
        rows.setdefault(e.ticket_id, []).append(e)
    return rows


def _is_due(t, evs: list, hours: dict, done: list[str], now: datetime) -> bool:
    """Open, past its deadline (sla_from + hours, the same one the list shows as breached), and not yet escalated by
    the System since sla_from (detail.system, not a NULL actor: a deleted person's tick has one too). Not
    "escalated = false": an early manual tick must not stop the managers hearing; a ticket escalated and then raised
    to a stricter severity has a new sla_from and can escalate again."""
    if t.status in done or t.severity not in hours or t.sla_paused_at is not None:
        return False  # on hold (and not late when it went on hold): the clock isn't running
    anchor = t.sla_from or t.created_at
    if anchor + timedelta(hours=hours[t.severity]) >= now:
        return False
    return not any(
        e.kind == "escalated" and (e.detail or {}).get("system") is True and e.created_at >= anchor
        for e in evs
    )


async def set_clock(db: AsyncSession, t: Ticket, settings: dict) -> None:
    """After a status or severity change (its rows already added): move sla_from by the clock() rule."""
    hours = ticket_service._hours(settings, "resolve_hours")
    done = ticket_service._done_keys(settings)
    evs = (await _clock_rows(db, [t.id])).get(t.id, [])
    moves = [(e.kind, e.detail, e.created_at) for e in evs if e.kind != "escalated"]
    first: dict = {}
    for kind, detail, _ in moves:
        first.setdefault(kind, (detail or {}).get("from"))
    _, anchor = clock(
        t.created_at, first.get("status", t.status), first.get("severity", t.severity), moves, hours, done
    )
    t.sla_from = None if anchor == t.created_at else anchor


async def escalate(db: AsyncSession, settings: dict, now: datetime) -> int:
    hours = ticket_service._hours(settings, "resolve_hours")
    done = ticket_service._done_keys(settings)
    if not hours:
        return 0
    # Left out in SQL: tickets the System already escalated for this deadline (they stay late until closed, and
    # loading them every tick would only grow); _is_due checks the same again on the fresh rows
    already_escalated = (
        select(TicketEvent.id)
        .where(
            TicketEvent.ticket_id == Ticket.id,
            TicketEvent.kind == "escalated",
            TicketEvent.detail["system"].astext == "true",
            TicketEvent.created_at >= func.coalesce(Ticket.sla_from, Ticket.created_at),
        )
        .exists()
    )
    # Candidates: open tickets past their deadline (the same SQL the list uses for "breached")
    q = select(Ticket).where(
        Ticket.deleted_at.is_(None),
        Ticket.severity.in_(list(hours)),
        ticket_service._due(settings, "resolve_hours", now) < now,
        ~already_escalated,
    )
    if done:
        q = q.where(Ticket.status.not_in(done))
    # Every open candidate (not a fixed batch: tickets already escalated must not crowd out new late ones), in chunks
    candidates = (await db.scalars(q.order_by(Ticket.created_at))).all()
    due = []
    for k in range(0, len(candidates), 500):
        chunk = candidates[k : k + 500]
        rows = await _clock_rows(db, [c.id for c in chunk])
        due += [c.id for c in chunk if _is_due(c, rows.get(c.id, []), hours, done, now)]
    count = 0
    for tid in due:
        if count >= 100:
            break
        t = await db.scalar(
            select(Ticket)
            .where(Ticket.id == tid)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if t is None or t.deleted_at is not None:
            continue  # someone is saving it right now: the next tick looks again
        # Held now: work the deadline out again from fresh rows (a change saved since the first read counts)
        if not _is_due(t, (await _clock_rows(db, [t.id])).get(t.id, []), hours, done, now):
            continue
        count += 1
        was = t.escalated
        t.escalated = True
        audit_service.record(
            db,
            actor=None,
            action="ticket.escalate",
            entity_type="ticket",
            entity_id=t.id,
            after={"escalated": True},
        )
        t.updated_at = now
        why = ROBOT_REASON_ESCALATE.format(h=f"{hours[t.severity]:g}")
        db.add(
            TicketEvent(
                ticket_id=t.id,
                actor_id=None,
                kind="escalated",
                detail={"from": was, "to": True, "system": True},
                reason=why,
            )
        )
        people = set(  # active assignees only: a ticket whose people left falls back to the raiser's manager
            (
                await db.scalars(
                    select(TicketAssignee.user_id)
                    .join(User, User.id == TicketAssignee.user_id)
                    .where(TicketAssignee.ticket_id == t.id, User.status == "active")
                )
            ).all()
        )
        base = people or ({t.created_by} - {None})
        bosses = (
            set(
                (
                    await db.scalars(
                        select(User.reporting_to).where(User.id.in_(base), User.reporting_to.is_not(None))
                    )
                ).all()
            )
            if base
            else set()
        )
        told = await _can_open_tickets(db, people | bosses)
        if not told:  # nobody on it and no manager to tell: the admins hear about it
            told = await _can_open_tickets(db, await _admins(db))
        if told:
            notification_service.notify(
                db,
                {u.id for u in told},
                "ticket.escalated",
                f"Escalated {settings['prefix']}{t.number}: {ticket_service.bell_name(t)}"[:200],
                why,
                ticket_service.link(t.id),
            )
    return count


@job("ticket_watch", any_time=True, module="tickets")
async def ticket_watch(db: AsyncSession) -> dict:
    """Runs every jobs tick, day and night (at night it only auto-assigns P1)."""
    settings = await ticket_settings_service.get_settings(db)
    now = datetime.now(timezone.utc)
    out = {
        "auto_assigned": await auto_assign(db, settings, now),
        "escalated": await escalate(db, settings, now),
    }
    await db.commit()  # one commit at the end: the job lock (released at the first commit) covers both
    return out
