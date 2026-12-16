"""Employee Monitoring, Team today: one row per person for one day, our own data joined with the monitoring server's.

Our part (attendance, breaks, leave, calls, emails, tasks, leads) never depends on the monitoring server: when it is
down, the page still shows ours and says so.

Who sees what: admins see everyone. Others see the people who report to them, and of those only what they may see
anyway: attendance with attendance.manage, work and leads with leads.view_all (a part they may not see is null).
"""

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.models.attendance import Attendance, AttendancePunch
from app.models.breaks import Break
from app.models.lead import Lead, LeadNote
from app.models.meetings import Meeting
from app.models.task import Task
from app.models.user import User
from app.services import attendance_service as att
from app.services import break_service, meeting_service
from app.services import monitoring_service as svc

log = logging.getLogger(__name__)

NOTE_KEYS = {"call": "calls", "email": "emails"}  # every other note kind counts as a note
NO_WORK = {"calls": 0, "emails": 0, "notes": 0, "tasks_done": 0, "open_leads": 0}


async def _work(db: AsyncSession, ids: list[int], day: date, today: bool, now: datetime) -> dict[int, dict]:
    out = {i: dict(NO_WORK) for i in ids}
    t0, t1 = att.to_utc(day, "00:00"), att.to_utc(day + timedelta(days=1), "00:00")
    for uid, kind, n in (
        await db.execute(
            select(LeadNote.user_id, LeadNote.kind, func.count())
            .where(LeadNote.user_id.in_(ids), LeadNote.created_at >= t0, LeadNote.created_at < t1)
            .group_by(LeadNote.user_id, LeadNote.kind)
        )
    ).all():
        out[uid][NOTE_KEYS.get(kind, "notes")] += n
    for uid, n in (
        await db.execute(
            select(Task.assignee_id, func.count())
            .where(
                Task.assignee_id.in_(ids),
                Task.status == "done",
                Task.completed_at >= t0,
                Task.completed_at < t1,
            )
            .group_by(Task.assignee_id)
        )
    ).all():
        out[uid]["tasks_done"] = n
    if today:  # open leads are "now": they mean nothing for a past day
        for uid, n in (
            await db.execute(
                select(Lead.assigned_to, func.count())
                .where(Lead.assigned_to.in_(ids), Lead.status != "closed")
                .group_by(Lead.assigned_to)
            )
        ).all():
            out[uid]["open_leads"] = n
    return out


async def _attendance(db: AsyncSession, people: list[User], day: date, now: datetime) -> dict[int, dict]:
    ids = [u.id for u in people]
    rows = {
        a.user_id: a
        for a in (
            await db.scalars(select(Attendance).where(Attendance.user_id.in_(ids), Attendance.day == day))
        ).all()
    }
    holidays = await att.holiday_set(db, day.year, day.year)
    today = att.local_day(now)
    if day == today:  # a night shift that began yesterday is still today's work until its check-out
        oldest = now - timedelta(hours=cfg().attendance.max_shift_hours)
        for a in (
            await db.scalars(
                select(Attendance).where(
                    Attendance.user_id.in_(ids),
                    Attendance.day == day - timedelta(days=1),
                    Attendance.check_in_at >= oldest,
                    Attendance.check_out_at.is_(None),
                )
            )
        ).all():
            if a.user_id not in rows or rows[a.user_id].check_in_at is None:
                rows[a.user_id] = a
    breaks = await break_service.minutes(db, list(rows.values()), now)
    on_break = set()
    if day == today:
        for uid in (
            await db.scalars(select(Break.user_id).where(Break.user_id.in_(ids), Break.ended_at.is_(None)))
        ).all():
            if await break_service.current(db, uid, now) is not None:  # not one forgotten on an earlier day
                on_break.add(uid)
    in_meeting = set()
    if day == today:
        for uid in (
            await db.scalars(
                select(Meeting.user_id).where(Meeting.user_id.in_(ids), Meeting.ended_at.is_(None))
            )
        ).all():
            if await meeting_service.current(db, uid, now) is not None:
                in_meeting.add(uid)
    meetings = await meeting_service.minutes(db, list(rows.values()), now)
    # Still checked in: the saved hours stop at the last check-out, so the time since the last check-in is added
    came = (
        dict(
            (
                await db.execute(
                    select(AttendancePunch.attendance_id, func.max(AttendancePunch.punched_at))
                    .where(
                        AttendancePunch.attendance_id.in_([a.id for a in rows.values()]),
                        AttendancePunch.punch_type == "in",
                    )
                    .group_by(AttendancePunch.attendance_id)
                )
            ).all()
        )
        if day == today
        else {}
    )
    out = {}
    for u in people:
        a = rows.get(u.id)
        in_now = bool(day == today and a and a.check_in_at and not a.check_out_at)
        worked = att.hours(a, now) * 60
        if in_now:
            worked = (a.total_seconds or 0) / 60 + max(
                0.0, (now - came.get(a.id, a.check_in_at)).total_seconds() / 60
            )
        out[u.id] = {
            "state": att._day_state(day, a, holidays, today, u.joined_on),
            "check_in": att.hm(a.check_in_at) if a else None,
            "check_out": att.hm(a.check_out_at) if a else None,
            "in_now": in_now,
            "worked_min": round(worked),
            "break_min": breaks.get(a.id, 0) if a else 0,
            "on_break": u.id in on_break,
            "meeting_min": meetings.get(a.id, 0) if a else 0,
            "in_meeting": u.id in in_meeting,
        }
    return out


def _now_state(attendance: dict | None, laptop: dict | None) -> str:
    """What the person does now, in one word. Attendance and breaks are ours and newer; the laptop adds what only it
    knows. An offline laptop keeps its last state, so only a lock still counts then."""
    status = (laptop or {}).get("status")
    if status == "LOCKED":
        return status
    if status and not laptop["online"]:
        status = None
    if attendance is None:  # may not see attendance: only what the laptop says
        return status or "UNKNOWN"
    if attendance["on_break"]:
        return "BREAK"
    if attendance.get("in_meeting"):
        return "MEETING"
    if attendance["in_now"]:
        return (
            status if status in ("WORKING", "BREAK", "MEETING") else "IN"
        )  # checked in, no laptop says more
    if attendance["state"] in ("leave", "half_day"):
        return "LEAVE"
    return "OUT"


async def team(db: AsyncSession, user: User, day: date, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    today = att.local_day(now)
    if day > today:
        raise AppError(422, "future_day", "Pick today or an earlier day.")
    perms = svc.perms(user)
    q = select(User).where(User.status == "active").order_by(User.name, User.id)
    if user.role != "admin":
        q = q.where(User.reporting_to == user.id)
    people = list((await db.scalars(q)).all())
    ids = [u.id for u in people]
    see_attendance = "attendance.manage" in perms and visible(user, "attendance")
    attendance = await _attendance(db, people, day, now) if see_attendance else {}
    work = await _work(db, ids, day, day == today, now) if "leads.view_all" in perms else {}

    await svc._let_go(db)
    laptops, link = {}, "ok"
    try:
        data = await svc.call(
            "GET",
            "/api/crm/team-day",
            params={"date": day.isoformat()},
            timeout=cfg().monitoring_link.team_timeout_seconds,
        )
        laptops = {p["employee_id"]: p for p in data["people"]}
    except AppError as e:
        link = "not_set_up" if e.code == "monitoring_not_set_up" else "down"
    except (ValueError, TypeError, KeyError, AttributeError):  # an answer that is not ours (a proxy's page)
        log.warning("monitoring.bad_answer", extra={"path": "/api/crm/team-day"})
        laptops, link = {}, "down"

    rows = []
    for u in people:
        a, p = attendance.get(u.id), laptops.get(str(u.id))
        laptop = None
        if p and (p.get("devices") or p.get("day")):
            d = (p.get("devices") or [{}])[0]
            laptop = {
                "status": p.get("status"),
                "online": bool(p.get("online")),
                "hostname": d.get("hostname"),
                "last_seen_at": d.get("last_seen_at"),
                "using": p.get("using"),
                "day": p.get("day"),
            }
        rows.append(
            {
                "user_id": u.id,
                "name": u.name,
                "department": u.branch,
                "job_title": u.job_title,
                "now": _now_state(a, laptop) if day == today else None,
                "attendance": a,
                "work": work.get(u.id),
                "laptop": laptop,
            }
        )
    return {
        "day": day,
        "today": day == today,
        "link": link,
        "page_size": cfg().monitoring_link.team_page_size,
        "sees": {"attendance": see_attendance, "work": "leads.view_all" in perms},
        "people": rows,
    }
