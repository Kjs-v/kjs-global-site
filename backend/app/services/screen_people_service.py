"""The TV's "Working on now" list, and who is on it (Manage dashboard > People).

Each person shown gets a status and, when they picked one up, the ticket they work on:
- status: available (checked in, taking work) | busy (checked in, not taking work) | break (on a break) | offline
  (not checked in). More (in a meeting) come later with their own switch; the TV shows `status_label` as it is.
- ticket: only one they picked up: assigned to them, not in the first status (Open) and not finished. Its title
  only when the panel's "details" option is on, else the number only (the TV is public).

Hidden people (show = false) are never sent to the TV. The order: available, busy, break, offline; by name.
"""

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.attendance import Attendance, AttendancePunch
from app.models.breaks import Break
from app.models.screen import ScreenPerson
from app.models.ticket import Ticket, TicketAssignee
from app.models.user import User
from app.services import (
    audit_service,
    break_service,
    screen_settings_service,
    ticket_settings_service,
)
from app.services.people_service import department
from app.services.screen_data import now_utc, on

LABELS = {"available": "Available", "busy": "Busy", "break": "On break", "offline": "Offline"}
ORDER = list(LABELS)


def initials(name: str) -> str:
    parts = name.split()
    return "".join(p[0] for p in parts[:2]).upper() if parts else "?"


async def choices(db: AsyncSession) -> dict[int, tuple[bool, bool]]:
    """user id -> (show, show_work) for everyone the super admin changed; anyone else is (True, True)."""
    rows = await db.scalars(select(ScreenPerson))
    return {r.user_id: (r.show, r.show_work) for r in rows}


async def hidden_ids(db: AsyncSession) -> set[int]:
    """People never named on the TV (the pop-ups use this too)."""
    return set(await db.scalars(select(ScreenPerson.user_id).where(ScreenPerson.show.is_(False))))


# ---------- Manage dashboard > People ----------


async def list_people(db: AsyncSession) -> dict:
    picked = await choices(db)
    users = await db.scalars(select(User).where(User.status == "active").order_by(User.name))
    return {
        "departments": cfg().people.departments,
        "people": [
            {
                "id": u.id,
                "name": u.name,
                "department": department(u.branch),
                "show": picked.get(u.id, (True, True))[0],
                "show_work": picked.get(u.id, (True, True))[1],
            }
            for u in users
        ],
    }


async def save_people(db: AsyncSession, actor: User, changes: list[dict]) -> dict:
    """Saves the switches the page changed ([{user_id, show, show_work}]). Only active people; one audit row."""
    if not changes:
        return await list_people(db)
    ids = [c["user_id"] for c in changes]
    if len(set(ids)) != len(ids):
        raise AppError(422, "bad_people", "A person is in the list twice.")
    active = set(await db.scalars(select(User.id).where(User.id.in_(ids), User.status == "active")))
    if missing := sorted(set(ids) - active):
        raise AppError(
            422, "bad_people", "Some people are not active staff. Reload the page.", {"ids": missing}
        )
    before = await choices(db)
    for c in changes:
        await db.execute(
            insert(ScreenPerson)
            .values(user_id=c["user_id"], show=c["show"], show_work=c["show_work"], updated_by=actor.id)
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    "show": c["show"],
                    "show_work": c["show_work"],
                    "updated_by": actor.id,
                    "updated_at": func.now(),
                },
            )
        )
    audit_service.record(
        db,
        actor=actor,
        action="screen_people.update",
        entity_type="screen_people",
        entity_id=None,
        before={str(i): list(before.get(i, (True, True))) for i in ids},
        after={str(c["user_id"]): [c["show"], c["show_work"]] for c in changes},
    )
    await db.commit()
    return await list_people(db)


# ---------- The TV's list ----------


async def breaks_now(db: AsyncSession, now: datetime) -> dict[int, datetime]:
    """user id -> when their break started, for everyone on a break right now by the attendance page's own rule
    (break_service.current: a break left open on an earlier day is not). Only open breaks are looked at (few)."""
    if not on("breaks"):
        return {}
    out = {}
    q = select(Break.user_id).join(User, User.id == Break.user_id)
    for uid in set(await db.scalars(q.where(Break.ended_at.is_(None), User.status == "active"))):
        b = await break_service.current(db, uid, now)
        if b is not None:
            out[uid] = b.started_at
    return out


async def _checked_in(db: AsyncSession, now: datetime) -> set[int]:
    """Who is checked in now: today's day (or yesterday's within max_shift_hours, a night shift) whose last punch
    is "in" (an older day without punches: no check-out yet). The rule of break_service._open_day, for everyone."""
    today = local_day(now)
    rows = list(
        await db.scalars(
            select(Attendance).where(
                Attendance.day.in_((today, today - timedelta(days=1))), Attendance.check_in_at.is_not(None)
            )
        )
    )
    last: dict[int, AttendancePunch] = {}
    if rows:
        punches = await db.scalars(
            select(AttendancePunch)
            .where(AttendancePunch.attendance_id.in_([r.id for r in rows]))
            .order_by(AttendancePunch.punched_at, AttendancePunch.id)
        )
        for p in punches:
            last[p.attendance_id] = p  # the latest wins
    longest = timedelta(hours=cfg().attendance.max_shift_hours)
    out: set[int] = set()
    for r in sorted(rows, key=lambda r: r.day):  # today's row last, so it decides
        p = last.get(r.id)
        is_in = p.punch_type == "in" if p else r.check_out_at is None
        started = p.punched_at if p else r.check_in_at
        if is_in and (r.day == today or now - started < longest):
            out.add(r.user_id)
        else:
            out.discard(r.user_id)
    return out


async def _picked_up(db: AsyncSession, ids: list[int], details: bool) -> dict[int, dict]:
    """user id -> the ticket they work on: assigned to them, past the first status (Open), not finished and not in a
    status that pauses the clock (On hold, Waiting for reply: nobody is working on it). The most recently changed one;
    one row per person from the database."""
    if not ids or not on("tickets"):
        return {}
    settings = await ticket_settings_service.get_settings(db)
    statuses = settings["statuses"]
    working = [x["key"] for x in statuses[1:] if not x.get("done") and not x.get("pause")]
    if not working:
        return {}
    terms = settings["terms"]
    q = (
        select(TicketAssignee.user_id, Ticket.number, Ticket.title, Ticket.status)
        .join(Ticket, Ticket.id == TicketAssignee.ticket_id)
        .where(TicketAssignee.user_id.in_(ids), Ticket.deleted_at.is_(None), Ticket.status.in_(working))
        .order_by(TicketAssignee.user_id, Ticket.updated_at.desc(), Ticket.id.desc())
        .distinct(TicketAssignee.user_id)
    )
    return {
        user_id: {
            "number": f"{settings['prefix']}{number}",
            "title": title if details else None,
            "status": terms.get(status, status),
        }
        for user_id, number, title, status in (await db.execute(q)).all()
    }


async def working_now(db: AsyncSession) -> dict:
    """The TV's list. {"show": false} when the super admin switched the panel off."""
    panel = (await screen_settings_service.get_settings(db))["panel"]
    if not panel["show"]:
        return {"show": False, "people": [], "count": 0}
    now = now_utc()
    picked = await choices(db)
    users = [
        u
        for u in await db.scalars(select(User).where(User.status == "active"))
        if picked.get(u.id, (True, True))[0]
    ]
    checked_in = await _checked_in(db, now) if on("attendance") else set()
    on_break = set(await breaks_now(db, now))

    def status(u: User) -> str:
        if u.id in on_break:  # before "offline": monitoring may still count them at work (break_service)
            return "break"
        if u.id not in checked_in:
            return "offline"
        return "available" if u.is_available else "busy"

    rows = [(status(u), u) for u in users]
    if not panel["breaks"]:
        rows = [(s, u) for s, u in rows if s != "break"]
    rows.sort(key=lambda x: (ORDER.index(x[0]), x[1].name.lower()))
    rows = rows[: cfg().screen.people_max]  # the offline end is cut first
    work = await _picked_up(
        db, [u.id for s, u in rows if s != "offline" and picked.get(u.id, (True, True))[1]], panel["details"]
    )
    return {
        "show": True,
        "count": len(rows),
        "people": [
            {
                "id": u.id,
                "name": u.name,
                "initials": initials(u.name),
                "status": s,
                "status_label": LABELS[s],
                "ticket": work.get(u.id),
            }
            for s, u in rows
        ],
    }
