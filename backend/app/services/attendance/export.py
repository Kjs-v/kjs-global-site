"""Attendance Excel export (admin reports): a detailed sheet and an employee summary sheet.

Moved out of attendance_service unchanged."""

import asyncio
import io
from datetime import date, timedelta

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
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


def _build_excel_workbook(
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
) -> io.BytesIO:
    wb = Workbook()
    ws_detail = wb.active
    ws_detail.title = "Detailed Attendance"

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")
    border_thin = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="thin", color="E2E8F0"),
    )

    headers = [
        "Emp ID",
        "Employee Name",
        "Email",
        "Date",
        "Day",
        "Shift",
        "Check In",
        "Check Out",
        "Hours Worked",
        "Status",
        "Source",
        "Break (min)",
    ]
    ws_detail.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws_detail.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = align_center

    # User summary aggregation
    emp_summary = {}

    cur_row = 2
    for u in users:
        emp_summary[u.id] = {
            "name": u.name,
            "email": u.email,
            "present": 0,
            "leave": 0,
            "absent": 0,
            "total_hours": 0.0,
        }
        shift = shifts.get(u.shift_id) if u.shift_id else None
        shift_label = shift.name if shift else "General Shift"

        d = start_date
        while d <= end_date:
            row = att_rows.get((u.id, d))
            state = _day_state(d, row, holidays, today_, u.joined_on, (u.id, d) in halves)

            if status_filter and state.lower() != status_filter.lower():
                d += timedelta(days=1)
                continue

            h = hours(row) if row else 0.0
            half_days.count(emp_summary[u.id], state, bool(row and row.check_in_at), d < today_)
            if state in ("present", "half_day"):
                emp_summary[u.id]["total_hours"] += h

            ws_detail.append(
                [
                    u.id,
                    u.name,
                    u.email,
                    d.strftime("%Y-%m-%d"),
                    d.strftime("%A"),
                    shift_label,
                    hm(row.check_in_at) if row else "—",
                    hm(row.check_out_at) if row else "—",
                    h if h > 0 else "—",
                    state.replace("_", " ").title(),
                    (row.source.title() if row and row.source else "—"),
                    (break_mins.get(row.id) or "—") if row else "—",
                ]
            )
            for col_idx in range(1, len(headers) + 1):
                c = ws_detail.cell(row=cur_row, column=col_idx)
                c.border = border_thin
                c.alignment = align_left if col_idx in (2, 3) else align_center
            cur_row += 1
            d += timedelta(days=1)

    # Auto-adjust column widths
    for col in ws_detail.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws_detail.column_dimensions[col_letter].width = max(max_len + 3, 12)

    # 5. Sheet 2: Employee Summary Matrix
    ws_sum = wb.create_sheet(title="Employee Summary")
    sum_headers = [
        "Emp ID",
        "Employee Name",
        "Email",
        "Days Present",
        "Days on Leave",
        "Days Absent",
        "Total Hours",
        "Avg Hours/Day",
    ]
    ws_sum.append(sum_headers)
    for col_idx in range(1, len(sum_headers) + 1):
        cell = ws_sum.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = align_center

    s_row = 2
    for uid, s in emp_summary.items():
        avg_h = round(s["total_hours"] / s["present"], 2) if s["present"] > 0 else 0.0
        ws_sum.append(
            [
                uid,
                s["name"],
                s["email"],
                s["present"],
                s["leave"],
                s["absent"],
                round(s["total_hours"], 2),
                avg_h,
            ]
        )
        for col_idx in range(1, len(sum_headers) + 1):
            c = ws_sum.cell(row=s_row, column=col_idx)
            c.border = border_thin
            c.alignment = align_left if col_idx in (2, 3) else align_center
        s_row += 1

    for col in ws_sum.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws_sum.column_dimensions[col_letter].width = max(max_len + 3, 14)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


async def export_excel(
    db: AsyncSession,
    start_date: date,
    end_date: date,
    user_id: int | None = None,
    status_filter: str | None = None,
) -> io.BytesIO:
    if end_date < start_date:
        raise AppError(422, "bad_dates", "End date cannot be earlier than start date.")
    max_days = cfg().attendance.max_export_days
    if (end_date - start_date).days + 1 > max_days:  # both days count: 1 Jan to 1 Jan is 1 day (TC-ATT-14)
        raise AppError(422, "range_too_large", f"Date range cannot exceed {max_days} days.")

    # 1. Fetch users
    uq = select(User).where(User.status == "active").order_by(User.name)
    if user_id:
        uq = uq.where(User.id == user_id)
    users = list((await db.scalars(uq)).all())
    if not users:
        raise AppError(404, "no_users", "No matching employees found.")

    # 2. Fetch shifts
    shifts = {s.id: s for s in (await db.scalars(select(Shift))).all()}

    # 3. Fetch attendance
    aq = select(Attendance).where(Attendance.day >= start_date, Attendance.day <= end_date)
    if user_id:
        aq = aq.where(Attendance.user_id == user_id)
    att_rows = {(r.user_id, r.day): r for r in (await db.scalars(aq)).all()}

    # 4. Holidays
    holidays = await holiday_set(db, start_date.year, end_date.year)
    today_ = today_local()
    break_mins = await break_service.minutes(db, list(att_rows.values()))
    halves = await half_days.approved(db, start_date, end_date, [u.id for u in users])

    return await asyncio.to_thread(
        _build_excel_workbook,
        users,
        shifts,
        att_rows,
        holidays,
        start_date,
        end_date,
        today_,
        status_filter,
        break_mins,
        halves,
    )
