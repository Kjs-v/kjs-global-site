"""Attendance: check in / out, week/month views, availability, and the team day.

Regularization requests live in app/services/attendance/regularization.py, the Excel export in
app/services/attendance/export.py."""

import calendar
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import hm, local_day, to_utc, today_local, tz  # noqa: F401 (also used as attendance_service.x)
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.attendance import Attendance, AttendancePunch
from app.models.shift import Shift
from app.models.user import AvailabilityLog, User
from app.services import audit_service, break_service, meeting_service, monitoring_link_service
from app.services.attendance import half_days
from app.services.calendar_service import CalendarService, holiday_set


def punch_status(check_in_at: datetime) -> str:
    """Attendance is marked 'present' on punch (late penalty and grace periods removed)."""
    return "present"


def hours(a: Attendance | None, now: datetime | None = None) -> float:
    if not a or not a.check_in_at:
        return 0.0
    sec = a.total_seconds or 0
    if sec == 0 and a.check_out_at:
        sec = max(0, int((a.check_out_at - a.check_in_at).total_seconds()))
    return round(sec / 3600, 2)


# ---------- Punching ----------
async def _row(db: AsyncSession, user_id: int, day: date, lock: bool = False) -> Attendance | None:
    q = select(Attendance).where(Attendance.user_id == user_id, Attendance.day == day)
    if lock:  # held until commit: a double tap waits for the first one and then sees its punch
        q = q.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(q)


async def _row_for_punch(db: AsyncSession, user_id: int, day: date) -> Attendance:
    """The day's row, created if missing, locked until commit. Two taps at once on a new day used to
    both insert a row (the second failed with an error); now the second waits and sees the first."""
    await db.execute(
        pg_insert(Attendance)
        .values(user_id=user_id, day=day, source="punch", total_seconds=0, status="present")
        .on_conflict_do_nothing(index_elements=["user_id", "day"])
    )
    return await _row(db, user_id, day, lock=True)


def _worked_seconds(punches: list[AttendancePunch]) -> int:
    """Time between each check-in and the check-out after it (breaks between them don't count)."""
    total, started = 0, None
    for p in sorted(punches, key=lambda x: (x.punched_at, x.id or 0)):
        if p.punch_type == "in":
            started = started or p.punched_at
        elif started is not None:
            total += max(0, int((p.punched_at - started).total_seconds()))
            started = None
    return total


async def _last_punch(db: AsyncSession, attendance_id: int) -> AttendancePunch | None:
    return await db.scalar(
        select(AttendancePunch)
        .where(AttendancePunch.attendance_id == attendance_id)
        .order_by(AttendancePunch.punched_at.desc(), AttendancePunch.id.desc())
        .limit(1)
    )


async def check_in(db: AsyncSession, user: User, now: datetime | None = None) -> Attendance:
    now = now or datetime.now(timezone.utc)
    day = local_day(now)
    # Locked, so these checks see a punch saved a moment ago (a double tap). A new row passes them.
    row = await _row_for_punch(db, user.id, day)
    if row.status == "leave":
        raise AppError(409, "on_leave", "You have an approved leave for today.")
    last = await _last_punch(db, row.id)
    if (last and last.punch_type == "in") or (not last and row.check_in_at and not row.check_out_at):
        punch_time = hm(last.punched_at if last else row.check_in_at)
        raise AppError(
            409,
            "already_checked_in",
            f"You are already checked in (at {punch_time}). Please check out first.",
        )
    if row.check_in_at is None:
        row.check_in_at = now
    row.check_out_at = None
    row.status = punch_status(now)

    punch = AttendancePunch(
        attendance_id=row.id,
        user_id=user.id,
        day=day,
        punch_type="in",
        punched_at=now,
    )
    db.add(punch)
    await db.flush()
    await break_service.on_check_in(db, user, now)
    await meeting_service.on_check_in(db, user, now)
    await monitoring_link_service.on_check_in(
        db, user.id, now
    )  # same transaction: no punch without its event

    audit_service.record(
        db,
        actor=user,
        action="attendance.check_in",
        entity_type="attendance",
        entity_id=row.id,
        after={"day": day.isoformat(), "at": hm(now), "status": row.status, "punch_type": "in"},
    )
    await db.commit()
    return row


async def check_out(
    db: AsyncSession, user: User, now: datetime | None = None, notes: str | None = None
) -> Attendance:
    now = now or datetime.now(timezone.utc)
    day = local_day(now)
    row = await _row(db, user.id, day, lock=True)  # locked: a double tap can't store two check-outs
    if row is None or row.check_in_at is None:
        # Working past midnight: the open day is yesterday's (a night shift counts on its start date)
        prev = await _row(db, user.id, day - timedelta(days=1), lock=True)
        # Only a real night shift (started under 16 h ago). A check-in forgotten yesterday must not
        # turn into a 33-hour day: that one is fixed with a regularization request.
        if prev is not None and prev.check_in_at is not None:
            last_prev = await _last_punch(db, prev.id)
            punch_start = last_prev.punched_at if last_prev else prev.check_in_at
            is_prev_in = (last_prev.punch_type == "in") if last_prev else (prev.check_out_at is None)
            if is_prev_in and (now - punch_start < timedelta(hours=cfg().attendance.max_shift_hours)):
                row = prev
    if row is None or row.check_in_at is None:
        raise AppError(409, "not_checked_in", "Please check in first.")

    last = await _last_punch(db, row.id)
    if (last and last.punch_type == "out") or (not last and row.check_out_at is not None):
        out_time = hm(last.punched_at if last else row.check_out_at)
        raise AppError(
            409, "already_checked_out", f"You are already checked out (at {out_time}). Please check in first."
        )

    session_start = last.punched_at if last else row.check_in_at
    session_seconds = max(0, int((now - session_start).total_seconds()))
    row.total_seconds = (row.total_seconds or 0) + session_seconds
    row.check_out_at = now

    punch = AttendancePunch(
        attendance_id=row.id,
        user_id=user.id,
        day=row.day,
        punch_type="out",
        punched_at=now,
        notes=notes,
    )
    db.add(punch)
    await db.flush()
    await break_service.on_check_out(db, user, row, now)
    await meeting_service.on_check_out(db, user, row, now)  # its MoM is then still to be written
    await monitoring_link_service.on_check_out(db, user.id, now)

    audit_service.record(
        db,
        actor=user,
        action="attendance.check_out",
        entity_type="attendance",
        entity_id=row.id,
        after={
            "day": row.day.isoformat(),
            "at": hm(now),
            "notes": notes,
            "punch_type": "out",
            "total_hours": round(row.total_seconds / 3600, 2),
        },
    )
    await db.commit()
    return row


async def today(db: AsyncSession, user: User, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    day = local_day(now)
    row = await _row(db, user.id, day)

    punches_data = []
    last = None
    if row:
        punches = (
            await db.scalars(
                select(AttendancePunch)
                .where(AttendancePunch.attendance_id == row.id)
                .order_by(AttendancePunch.punched_at.asc())
            )
        ).all()
        punches_data = [
            {
                "id": p.id,
                "type": p.punch_type,
                "time": hm(p.punched_at),
                "notes": p.notes,
                "at": p.punched_at.isoformat(),
            }
            for p in punches
        ]
        if punches:
            last = punches[-1]

    is_in = False
    if row and row.check_in_at:
        if last:
            is_in = last.punch_type == "in"
        else:
            is_in = row.check_out_at is None

    total_sec = (row.total_seconds or 0) if row else 0
    if row and is_in:
        start_at = last.punched_at if last else row.check_in_at
        total_sec += max(0, int((now - start_at).total_seconds()))

    on_break = await break_service.current(db, user.id, now)
    in_meeting = await meeting_service.current(db, user.id, now)
    c = cfg().app
    shift_str = f"{c.shift_start}–{c.shift_end}"
    shift_name = "General Shift"
    shift_code = "GEN"
    if user.shift_id:
        shift = await db.get(Shift, user.shift_id)
        if shift:
            shift_str = f"{shift.start_time.strftime('%H:%M')}–{shift.end_time.strftime('%H:%M')}"
            shift_name = shift.name
            shift_code = shift.code
    return {
        "day": day,
        "check_in": hm(row.check_in_at) if row else None,
        "check_out": hm(row.check_out_at) if (row and not is_in) else None,
        "status": row.status if row else None,
        "hours": round(total_sec / 3600, 2),
        "shift": shift_str,
        "shift_name": shift_name,
        "shift_code": shift_code,
        "is_available": user.is_available,
        "is_checked_in": is_in,
        "on_break_since": on_break.started_at.isoformat() if on_break else None,
        "meeting": {
            "id": in_meeting.id,
            "since": in_meeting.started_at.isoformat(),
            "kind": in_meeting.kind,
            "title": in_meeting.title,
        }
        if in_meeting
        else None,
        "punches": punches_data,
    }


# ---------- Week view ----------
def _day_state(
    d: date,
    row: Attendance | None,
    holidays: set[date],
    today_: date,
    joined_on: date | None = None,
    half: bool = False,  # approved half day (half_days.approved): it stays one after they check in
) -> str:
    if row and row.check_in_at:
        return (
            "half_day" if half and d not in holidays else row.status
        )  # a holiday takes no leave: just worked
    if row and (row.status == "leave" or (row.status == "half_day" and d not in holidays)):
        return row.status  # a half day whose day became a holiday: nobody was absent for the other half
    if d in holidays:
        return "holiday"
    if d.weekday() == 6:
        return "off"
    if joined_on and d < joined_on:
        return "not_joined"
    return "upcoming" if d >= today_ else "absent"


async def week(db: AsyncSession, user_id: int, week_start: date, now: datetime | None = None) -> dict:
    week_start -= timedelta(days=week_start.weekday())  # always a Monday
    days = [week_start + timedelta(days=i) for i in range(7)]
    target_user = await db.get(User, user_id)
    joined_on = target_user.joined_on if target_user else None
    rows = {
        r.day: r
        for r in (
            await db.scalars(
                select(Attendance).where(
                    Attendance.user_id == user_id, Attendance.day >= days[0], Attendance.day <= days[-1]
                )
            )
        ).all()
    }
    all_punches = (
        await db.scalars(
            select(AttendancePunch).where(
                AttendancePunch.user_id == user_id,
                AttendancePunch.day >= days[0],
                AttendancePunch.day <= days[-1],
            )
        )
    ).all()
    punches_by_day: dict[date, list[AttendancePunch]] = {}
    for p in all_punches:
        punches_by_day.setdefault(p.day, []).append(p)

    holidays = await holiday_set(db, days[0].year, days[-1].year)
    now_dt = now or datetime.now(timezone.utc)
    break_mins = await break_service.minutes(db, list(rows.values()), now_dt)
    today_ = local_day(now_dt)
    halves = await half_days.approved(db, days[0], days[-1], [user_id])
    out, summary = [], {"present": 0, "leave": 0, "absent": 0, "holiday": 0, "not_joined": 0}
    for d in days:
        row = rows.get(d)
        state = _day_state(d, row, holidays, today_, joined_on, (user_id, d) in halves)
        half_days.count(summary, state, bool(row and row.check_in_at), d < today_)
        d_punches = punches_by_day.get(d, [])
        d_punches.sort(key=lambda x: x.punched_at)
        punches_out = [{"type": p.punch_type, "time": hm(p.punched_at), "notes": p.notes} for p in d_punches]
        is_in = False
        if row and row.check_in_at:
            if d_punches:
                is_in = d_punches[-1].punch_type == "in"
            else:
                is_in = row.check_out_at is None

        co_time = hm(row.check_out_at) if (row and not is_in) else None
        day_hrs = hours(row)
        if d == today_ and is_in and row:
            last_p = d_punches[-1] if d_punches else None
            start_at = last_p.punched_at if last_p else row.check_in_at
            live_sec = (row.total_seconds or 0) + max(0, int((now_dt - start_at).total_seconds()))
            day_hrs = round(live_sec / 3600, 2)

        out.append(
            {
                "day": d,
                "state": state,
                "check_in": hm(row.check_in_at) if row else None,
                "check_out": co_time,
                "hours": day_hrs,
                "working_day": CalendarService.is_working_day(d, holidays),
                "is_checked_in": is_in,
                "punches": punches_out,
                "break_minutes": break_mins.get(row.id, 0) if row else 0,
            }
        )
    total = round(sum(x["hours"] for x in out), 2)
    return {"week_start": week_start, "days": out, "summary": summary, "total_hours": total}


# ---------- Availability ----------
async def set_availability(db: AsyncSession, user: User, value: bool) -> bool:
    if user.is_available != value:
        user.is_available = value
        db.add(AvailabilityLog(user_id=user.id, value=value, changed_at=datetime.now(timezone.utc)))
        audit_service.record(
            db,
            actor=user,
            action="user.availability",
            entity_type="user",
            entity_id=user.id,
            after={"is_available": value},
        )
        await db.commit()
    return value


# ---------- Team view ----------
async def team_day(db: AsyncSession, day: date) -> list[dict]:
    q = (
        select(User, Attendance)
        .outerjoin(Attendance, (Attendance.user_id == User.id) & (Attendance.day == day))
        .where(User.status == "active")
        .order_by(User.name)
    )
    holidays = await holiday_set(db, day.year, day.year)
    today_ = local_day(datetime.now(timezone.utc))
    halves = await half_days.approved(db, day, day)
    return [
        {
            "user_id": u.id,
            "name": u.name,
            "is_available": u.is_available,
            "state": _day_state(day, a, holidays, today_, u.joined_on, (u.id, day) in halves),
            "check_in": hm(a.check_in_at) if a else None,
            "check_out": hm(a.check_out_at) if a else None,
            "hours": hours(a),
        }
        for u, a in (await db.execute(q)).all()
    ]


# ---------- Month View (Zoho-Style Calendar Grid) ----------
async def month(
    db: AsyncSession, user_id: int, year: int, month_num: int, now: datetime | None = None
) -> dict:
    if not (1 <= month_num <= 12):
        raise AppError(422, "bad_month", "Month must be between 1 and 12.")
    if not (2000 <= year <= 2100):
        raise AppError(422, "bad_year", "Year must be between 2000 and 2100.")

    _, num_days = calendar.monthrange(year, month_num)
    start_date = date(year, month_num, 1)
    end_date = date(year, month_num, num_days)

    target_user = await db.get(User, user_id)
    joined_on = target_user.joined_on if target_user else None
    shift_name = "General Shift"
    shift_str = "09:30–18:30"
    shift_code = "GEN"
    if target_user and target_user.shift_id:
        shift = await db.get(Shift, target_user.shift_id)
        if shift:
            shift_name = shift.name
            shift_str = f"{shift.start_time.strftime('%H:%M')}–{shift.end_time.strftime('%H:%M')}"
            shift_code = shift.code

    rows = {
        r.day: r
        for r in (
            await db.scalars(
                select(Attendance).where(
                    Attendance.user_id == user_id, Attendance.day >= start_date, Attendance.day <= end_date
                )
            )
        ).all()
    }
    holidays = await holiday_set(db, year, year)
    today_ = local_day(now or datetime.now(timezone.utc))
    break_mins = await break_service.minutes(db, list(rows.values()), now)
    halves = await half_days.approved(db, start_date, end_date, [user_id])

    days_out = []
    summary = {"present": 0, "leave": 0, "absent": 0, "holiday": 0, "off": 0, "not_joined": 0, "upcoming": 0}
    working_days_count = 0

    for day_i in range(1, num_days + 1):
        cur_date = date(year, month_num, day_i)
        is_working = CalendarService.is_working_day(cur_date, holidays)
        if is_working:
            working_days_count += 1

        row = rows.get(cur_date)
        state = _day_state(cur_date, row, holidays, today_, joined_on, (user_id, cur_date) in halves)
        half_days.count(summary, state, bool(row and row.check_in_at), cur_date < today_)

        days_out.append(
            {
                "day": cur_date.isoformat(),
                "day_num": day_i,
                "weekday": cur_date.weekday(),  # 0=Mon..6=Sun
                "state": state,
                "check_in": hm(row.check_in_at) if row else None,
                "check_out": hm(row.check_out_at) if row else None,
                "hours": hours(row),
                "working_day": is_working,
                "source": row.source if row else None,
                "break_minutes": break_mins.get(row.id, 0) if row else 0,
            }
        )

    total_hours = round(sum(d["hours"] for d in days_out), 2)
    return {
        "year": year,
        "month": month_num,
        "month_name": calendar.month_name[month_num],
        "user_id": user_id,
        "user_name": target_user.name if target_user else "",
        "shift": {"name": shift_name, "code": shift_code, "hours": shift_str},
        "days": days_out,
        "summary": summary,
        "total_hours": total_hours,
        "working_days": working_days_count,
    }
