"""Employee Monitoring, Reports: everyone's totals for a range of days, in one table and as Excel.

Who sees whom is the same as Team today (monitoring_team_service). Our part comes from our own database; the laptop part is
one call to the monitoring server, and when it is down the report says so and shows ours.
"""

import asyncio
import io
from datetime import date, datetime, timedelta, timezone

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.models.attendance import Attendance, AttendancePunch
from app.models.lead import Lead, LeadNote
from app.models.leave import LeaveRequest
from app.models.task import Task
from app.models.user import User
from app.services import attendance_service as att
from app.services import audit_service, break_service
from app.services import monitoring_service as svc

LAPTOP_SUMS = ("worked_min", "active_min", "idle_min", "productive_min", "neutral_min", "unproductive_min")


async def _attendance(
    db: AsyncSession, people: list[User], start: date, end: date, now: datetime
) -> dict[int, dict]:
    rows = {
        (a.user_id, a.day): a
        for a in (
            await db.scalars(
                select(Attendance).where(
                    Attendance.user_id.in_([u.id for u in people]),
                    Attendance.day >= start,
                    Attendance.day <= end,
                )
            )
        ).all()
    }
    breaks = await break_service.minutes(db, list(rows.values()), now)
    holidays = await att.holiday_set(db, start.year, end.year)
    today = att.local_day(now)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    # Still checked in: the saved hours stop at the last check-out, so the time since the last check-in is added (as on Team today)
    oldest = now - timedelta(hours=cfg().attendance.max_shift_hours)
    running = [
        a
        for a in rows.values()
        if a.check_in_at and not a.check_out_at and (a.day == today or a.check_in_at >= oldest)
    ]
    last_day = (
        dict(
            (
                await db.execute(
                    select(Attendance.user_id, func.max(Attendance.day))
                    .where(
                        Attendance.user_id.in_([a.user_id for a in running]),
                        Attendance.check_in_at.is_not(None),
                    )
                    .group_by(Attendance.user_id)
                )
            ).all()
        )
        if running
        else {}
    )
    open_ids = [
        a.id for a in running if a.day == last_day[a.user_id]
    ]  # checked in again since: that check-out was forgotten
    came = (
        dict(
            (
                await db.execute(
                    select(AttendancePunch.attendance_id, func.max(AttendancePunch.punched_at))
                    .where(AttendancePunch.attendance_id.in_(open_ids), AttendancePunch.punch_type == "in")
                    .group_by(AttendancePunch.attendance_id)
                )
            ).all()
        )
        if open_ids
        else {}
    )

    def worked(a: Attendance) -> int:
        if a.id not in open_ids:
            return round(att.hours(a, now) * 60)
        return round(
            (a.total_seconds or 0) / 60 + max(0.0, (now - came.get(a.id, a.check_in_at)).total_seconds() / 60)
        )

    # Checking in on a half day turns its row into "present", so the leave itself is asked
    halves = set(
        (
            await db.execute(
                select(LeaveRequest.user_id, LeaveRequest.start_date).where(
                    LeaveRequest.user_id.in_([u.id for u in people]),
                    LeaveRequest.status == "approved",
                    LeaveRequest.is_half_day.is_(True),
                    LeaveRequest.start_date >= start,
                    LeaveRequest.start_date <= end,
                )
            )
        )
        .tuples()
        .all()
    )

    out = {}
    for u in people:
        n = {"present": 0, "leave": 0, "absent": 0, "worked_min": 0, "break_min": 0}
        for d in days:
            a = rows.get((u.id, d))
            state = att._day_state(d, a, holidays, today, u.joined_on)
            came_in = a is not None and a.check_in_at is not None
            if came_in:
                n["worked_min"] += worked(a)
                n["break_min"] += breaks.get(a.id, 0)
            if state == "half_day" or (
                came_in and (u.id, d) in halves
            ):  # as leave counts it: half a day of leave, the other half is attended or not
                n["leave"] += 0.5
                if came_in:
                    n["present"] += 0.5
                elif d < today:
                    n["absent"] += 0.5
            elif came_in:
                n["present"] += 1
            elif state == "leave":
                n["leave"] += 1
            elif state == "absent":
                n["absent"] += 1
        out[u.id] = n
    return out


async def _work(db: AsyncSession, ids: list[int], start: date, end: date) -> dict[int, dict]:
    out = {i: {"calls": 0, "emails": 0, "tasks_done": 0, "leads_closed": 0} for i in ids}
    t0, t1 = att.to_utc(start, "00:00"), att.to_utc(end + timedelta(days=1), "00:00")
    for uid, kind, n in (
        await db.execute(
            select(LeadNote.user_id, LeadNote.kind, func.count())
            .where(
                LeadNote.user_id.in_(ids),
                LeadNote.kind.in_(("call", "email")),
                LeadNote.created_at >= t0,
                LeadNote.created_at < t1,
            )
            .group_by(LeadNote.user_id, LeadNote.kind)
        )
    ).all():
        out[uid]["calls" if kind == "call" else "emails"] = n
    for key, owner, status, done, at in (
        ("tasks_done", Task.assignee_id, Task.status, "done", Task.completed_at),
        ("leads_closed", Lead.assigned_to, Lead.status, "closed", Lead.resolved_at),
    ):
        for uid, n in (
            await db.execute(
                select(owner, func.count())
                .where(owner.in_(ids), status == done, at >= t0, at < t1)
                .group_by(owner)
            )
        ).all():
            out[uid][key] = n
    return out


def _laptop(p: dict) -> dict:
    """Per laptop day, so people with more days do not look busier."""
    days = max(1, int(p["days"]))
    return {
        "days": int(p["days"]),
        "locks": int(p["lock_count"]),
        "productive_pct": p["productive_pct"],
        **{k: round(int(p[k]) / days) for k in LAPTOP_SUMS},
    }


async def report(db: AsyncSession, user: User, start: date, end: date, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    if end < start:
        raise AppError(422, "bad_dates", "The last day cannot be before the first day.")
    if end > att.local_day(now):
        raise AppError(422, "future_day", "Pick today or an earlier day.")
    most = cfg().monitoring_link.report_max_days
    if (end - start).days + 1 > most:
        raise AppError(422, "range_too_large", f"The range cannot be longer than {most} days.")
    perms = svc.perms(user)
    q = select(User).where(User.status == "active").order_by(User.name, User.id)
    if user.role != "admin":
        q = q.where(User.reporting_to == user.id)
    people = list((await db.scalars(q)).all())
    see_attendance = "attendance.manage" in perms and visible(user, "attendance")
    see_work = "leads.view_all" in perms
    attendance = await _attendance(db, people, start, end, now) if see_attendance else {}
    work = await _work(db, [u.id for u in people], start, end) if see_work else {}

    await svc._let_go(db)
    laptops, link = {}, "ok"
    try:
        data = await svc.call(
            "GET",
            "/api/crm/reports/team",
            params={"from": start.isoformat(), "to": end.isoformat()},
            timeout=cfg().monitoring_link.team_timeout_seconds,
        )
        laptops = {p["employee_id"]: _laptop(p) for p in data["people"]}
    except AppError as e:
        link = "not_set_up" if e.code == "monitoring_not_set_up" else "down"
    except (ValueError, TypeError, KeyError, AttributeError):  # an answer that is not ours
        laptops, link = {}, "down"
    return {
        "from": start,
        "to": end,
        "link": link,
        "max_days": most,
        "sees": {"attendance": see_attendance, "work": see_work},
        "people": [
            {
                "user_id": u.id,
                "name": u.name,
                "department": u.branch,
                "attendance": attendance.get(u.id),
                "work": work.get(u.id),
                "laptop": laptops.get(str(u.id)),
            }
            for u in people
        ],
    }


# ---------- Excel ----------
def _per_day(total: int, days: int) -> int | None:
    return round(total / days) if days else None


def _workbook(data: dict, department: str | None) -> bytes:
    a, w, lap = data["sees"]["attendance"], data["sees"]["work"], data["link"] == "ok"
    heads = [
        "Employee",
        "Department",
        *(
            ["Days present", "Days on leave", "Days absent", "Worked per day (min)", "Break per day (min)"]
            if a
            else []
        ),
        *(
            ["Days on laptop", "Active per day (min)", "Idle per day (min)", "Productive %", "Locks"]
            if lap
            else []
        ),
        *(["Calls", "Emails", "Tasks done", "Leads closed"] if w else []),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Employee Monitoring"
    ws.append(heads)
    for c in ws[1]:
        c.font = Font(bold=True)
    for p in data["people"]:
        if department is not None and p["department"] != department:
            continue
        row = [p["name"], p["department"]]
        if a:
            n = p["attendance"]
            row += [
                n["present"],
                n["leave"],
                n["absent"],
                _per_day(n["worked_min"], n["present"]),
                _per_day(n["break_min"], n["present"]),
            ]
        if lap:
            x = p["laptop"]
            row += (
                [x["days"], x["active_min"], x["idle_min"], x["productive_pct"], x["locks"]]
                if x
                else [None] * 5
            )
        if w:
            row += [p["work"][k] for k in ("calls", "emails", "tasks_done", "leads_closed")]
        ws.append(row)
        for c in ws[ws.max_row][:2]:
            if c.value is not None:
                c.data_type = "s"  # a name like "=1+1" stays text, never a formula
    for i, h in enumerate(heads, 1):
        ws.column_dimensions[get_column_letter(i)].width = 28 if i == 1 else max(12, len(h) + 2)
    ws.freeze_panes = "B2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


async def excel(db: AsyncSession, user: User, start: date, end: date, department: str | None) -> bytes:
    data = await report(db, user, start, end)
    if data["link"] == "down":  # a file outlives the moment: never one that silently misses its laptop half
        raise AppError(
            503, "monitoring_unreachable", "The monitoring server is not answering. Try again in a minute."
        )
    audit_service.record(
        db,
        actor=user,
        action="monitoring.report_exported",
        entity_type="report",
        entity_id=0,
        after={"from": start.isoformat(), "to": end.isoformat(), "department": department},
    )
    await db.commit()
    return await asyncio.to_thread(_workbook, data, department)  # openpyxl is slow and blocking
