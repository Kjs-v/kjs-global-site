"""The team attendance report: one row per person per day, and each person's totals. The screen (GET /attendance/report)
and the Excel (export.py) use these same rows, so they never disagree."""

import asyncio
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import hm, today_local
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.attendance import Attendance
from app.models.shift import Shift
from app.models.user import User
from app.services import break_service
from app.services.attendance import half_days
from app.services.attendance_service import _day_state, hours
from app.services.calendar_service import holiday_set


def _work_out(
    users: list[User],
    shifts: dict[int, Shift],
    att_rows: dict[tuple[int, date], Attendance],
    holidays: set[date],
    start_date: date,
    end_date: date,
    today_: date,
    status_filter: str | None,
    break_mins: dict[int, int],
    halves: set[tuple[int, date]],
) -> dict:
    """{"detail": [...], "summary": [...]}. With a status filter the totals count only the days it lets through."""
    detail, summary = [], []
    for u in users:
        total = {
            "user_id": u.id,
            "name": u.name,
            "email": u.email,
            "present": 0,
            "leave": 0,
            "absent": 0,
            "total_hours": 0.0,
        }
        shift = shifts.get(u.shift_id) if u.shift_id else None
        d = start_date - timedelta(days=1)
        while d < end_date:
            d += timedelta(days=1)
            row = att_rows.get((u.id, d))
            state = _day_state(d, row, holidays, today_, u.joined_on, (u.id, d) in halves)
            if status_filter and state.lower() != status_filter.lower():
                continue
            h = hours(row) if row else 0.0
            half_days.count(total, state, bool(row and row.check_in_at), d < today_)
            if state in ("present", "half_day"):
                total["total_hours"] += h
            detail.append(
                {
                    "user_id": u.id,
                    "name": u.name,
                    "email": u.email,
                    "day": d,
                    "shift": shift.name if shift else "General Shift",
                    "check_in": hm(row.check_in_at) if row else None,
                    "check_out": hm(row.check_out_at) if row else None,
                    "hours": h,
                    "state": state,
                    "source": (row.source or None) if row else None,
                    "break_minutes": break_mins.get(row.id, 0) if row else 0,
                }
            )
        total["total_hours"] = round(total["total_hours"], 2)
        total["avg_hours"] = (
            round(total["total_hours"] / total["present"], 2) if total["present"] > 0 else 0.0
        )
        summary.append(total)
    return {"detail": detail, "summary": summary}


async def rows(
    db: AsyncSession,
    start_date: date,
    end_date: date,
    user_id: int | None = None,
    status_filter: str | None = None,
) -> dict:
    if end_date < start_date:
        raise AppError(422, "bad_dates", "End date cannot be earlier than start date.")
    max_days = cfg().attendance.max_export_days
    if (end_date - start_date).days + 1 > max_days:  # both days count: 1 Jan to 1 Jan is 1 day (TC-ATT-14)
        raise AppError(422, "range_too_large", f"Date range cannot exceed {max_days} days.")

    uq = select(User).where(User.status == "active").order_by(User.name, User.id)
    aq = select(Attendance).where(Attendance.day >= start_date, Attendance.day <= end_date)
    if user_id:
        uq = uq.where(User.id == user_id)
        aq = aq.where(Attendance.user_id == user_id)
    users = list((await db.scalars(uq)).all())
    if not users:
        raise AppError(404, "no_users", "No matching employees found.")
    shifts = {s.id: s for s in (await db.scalars(select(Shift))).all()}
    att_rows = {(r.user_id, r.day): r for r in (await db.scalars(aq)).all()}
    holidays = await holiday_set(db, start_date.year, end_date.year)
    break_mins = await break_service.minutes(db, list(att_rows.values()))
    halves = await half_days.approved(db, start_date, end_date, [u.id for u in users])
    return await asyncio.to_thread(  # everyone x a year is a lot of days: not on the event loop
        _work_out,
        users,
        shifts,
        att_rows,
        holidays,
        start_date,
        end_date,
        today_local(),
        status_filter,
        break_mins,
        halves,
    )


async def preview(
    db: AsyncSession,
    start_date: date,
    end_date: date,
    user_id: int | None = None,
    status_filter: str | None = None,
    page: int = 1,
) -> dict:
    """What the screen shows: every total, and one page of the days."""
    data = await rows(db, start_date, end_date, user_id, status_filter)
    size, total = cfg().attendance.report_page_size, len(data["detail"])
    pages = max(1, -(-total // size))
    page = min(page, pages)  # the filters changed under an old page number: the last page, not an empty one
    return {
        "page": page,
        "pages": pages,
        "total": total,
        "detail": data["detail"][(page - 1) * size : page * size],
        "summary": data["summary"],
    }
