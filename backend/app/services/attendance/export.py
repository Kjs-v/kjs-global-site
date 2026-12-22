"""Attendance Excel export: a detailed sheet and an employee summary sheet. The rows come from report.py (the same ones the
screen shows); this file only writes them."""

import asyncio
import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.attendance import report

DETAIL_HEADS = [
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
SUMMARY_HEADS = [
    "Emp ID",
    "Employee Name",
    "Email",
    "Days Present",
    "Days on Leave",
    "Days Absent",
    "Total Hours",
    "Avg Hours/Day",
]


def write_sheet(ws, heads: list[str], lines: list[list], min_width: int) -> None:
    font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    center = Alignment(horizontal="center", vertical="center")
    left = Alignment(horizontal="left", vertical="center")
    side = Side(style="thin", color="E2E8F0")
    border = Border(left=side, right=side, top=side, bottom=side)
    ws.append(heads)
    for c in ws[1]:
        c.font, c.fill, c.alignment = font, fill, center
    for n, line in enumerate(lines, 2):
        for i, value in enumerate(line, 1):
            c = ws.cell(n, i, value)  # never ws[n] or ws.max_row here: both read every cell so far again
            c.border = border
            c.alignment = left if i in (2, 3) else center
            if isinstance(c.value, str):
                c.data_type = "s"  # a name like "=1+1" stays text, never a formula
    for i, col in enumerate(ws.columns, 1):
        longest = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[get_column_letter(i)].width = max(longest + 3, min_width)


def _workbook(data: dict) -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "Detailed Attendance"
    write_sheet(
        ws,
        DETAIL_HEADS,
        [
            [
                r["user_id"],
                r["name"],
                r["email"],
                r["day"].strftime("%Y-%m-%d"),
                r["day"].strftime("%A"),
                r["shift"],
                r["check_in"] or "—",
                r["check_out"] or "—",
                r["hours"] if r["hours"] > 0 else "—",
                r["state"].replace("_", " ").title(),
                (r["source"] or "—").title(),
                r["break_minutes"] or "—",
            ]
            for r in data["detail"]
        ],
        12,
    )
    keys = ("user_id", "name", "email", "present", "leave", "absent", "total_hours", "avg_hours")
    write_sheet(
        wb.create_sheet(title="Employee Summary"),
        SUMMARY_HEADS,
        [[s[k] for k in keys] for s in data["summary"]],
        14,
    )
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
    data = await report.rows(db, start_date, end_date, user_id, status_filter)
    return await asyncio.to_thread(_workbook, data)
