"""The leave report: every request touching the dates, and what happened to each balance in them. The screen and the Excel
use these same rows. Never a reason or a document: they may be about someone's health."""

import asyncio
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.clock import today_local
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.leave import LeaveDay, LeaveRequest
from app.models.leave_ledger import LeaveLedger, LeaveType
from app.models.user import User
from app.services.attendance.export import write_sheet
from app.services.calendar_service import CalendarService, holiday_set
from app.services.leave import ledger

HOW = ("paid", "unpaid", "advance", "short")
# A column per reason a balance changes: together they are the whole change
MOVES = {
    "given": ("auto_credit", "manual_credit"),
    "carried": ("carry_forward",),
    "leave": ("deduct", "reversal"),
    "waiting": ("reserve", "release"),
    "by_hand": ("manual_debit",),
    "ended": ("expiry",),
    "encashed": ("encashment",),
}
REQUEST_HEADS = [
    "Emp ID",
    "Employee Name",
    "Department",
    "Manager",
    "Type",
    "From",
    "To",
    "Half",
    "Status",
    "Days in these dates",
    "From the balance",
    "Unpaid",
    "Advance",
    "Not split yet",
]
BALANCE_HEADS = [
    "Emp ID",
    "Employee Name",
    "Department",
    "Type",
    "Given",
    "Carried on",
    "Leave taken",
    "Leave waiting",
    "Taken by HR",
    "Ended",
    "Encashed",
    "Balance today",
]


@dataclass
class Filters:
    start: date
    end: date
    user_id: int | None = None
    department: str = ""
    manager_id: int | None = None
    leave_type: str = ""
    status: str = ""

    def people(self, q):
        if self.user_id:
            q = q.where(User.id == self.user_id)
        if self.department:
            q = q.where(User.branch == self.department)
        if self.manager_id:
            q = q.where(User.reporting_to == self.manager_id)
        return q


async def _requests(db: AsyncSession, f: Filters, types: dict[str, LeaveType]) -> list[dict]:
    boss = aliased(User)
    q = (
        select(LeaveRequest, User, boss.name)
        .join(User, User.id == LeaveRequest.user_id)
        .outerjoin(boss, boss.id == User.reporting_to)
        .where(LeaveRequest.start_date <= f.end, LeaveRequest.end_date >= f.start)
        .order_by(LeaveRequest.start_date, User.name, LeaveRequest.id)
    )
    if f.leave_type:
        q = q.where(LeaveRequest.leave_type == f.leave_type)
    if f.status:
        q = q.where(LeaveRequest.status == f.status)
    found = (await db.execute(f.people(q))).all()
    split: dict[int, dict[str, float]] = defaultdict(lambda: dict.fromkeys(HOW, 0.0))
    ids = [r.id for r, _, _ in found if r.status in ("pending", "approved")]
    days = select(LeaveDay).where(
        LeaveDay.request_id.in_(ids), LeaveDay.day >= f.start, LeaveDay.day <= f.end
    )
    for d in await db.scalars(days):
        split[d.request_id][d.how] = round(split[d.request_id][d.how] + float(d.days), 2)
    holidays = await holiday_set(db, f.start.year, f.end.year)

    def in_dates(r: LeaveRequest) -> float:
        if r.is_half_day:
            return 0.5
        first, last = max(r.start_date, f.start), min(r.end_date, f.end)
        return float(CalendarService.working_days_between(first, last, holidays))

    return [
        {
            "id": r.id,
            "employee_code": u.employee_code,
            "name": u.name,
            "department": u.branch,
            "manager": manager,
            "type": types[r.leave_type].name if r.leave_type in types else r.leave_type,
            "start_date": r.start_date,
            "end_date": r.end_date,
            "half": r.half_day_session if r.is_half_day else None,
            "status": r.status,
            "days": in_dates(r),
            "split": split.get(r.id),  # None: asked before balances started, or not a leave any more
        }
        for r, u, manager in found
    ]


async def _balances(db: AsyncSession, f: Filters, types: dict[str, LeaveType]) -> list[dict]:
    """Per person and type, everyone who has a ledger (people who left too)."""
    today, order = today_local(), list(types.values())
    rows: dict[int, list[LeaveLedger]] = defaultdict(list)
    q = select(LeaveLedger).join(User, User.id == LeaveLedger.user_id).order_by(LeaveLedger.id)
    for r in await db.scalars(f.people(q)):
        rows[r.user_id].append(r)
    out = []
    for u in await db.scalars(select(User).where(User.id.in_(list(rows))).order_by(User.name, User.id)):
        for line in ledger.lines(order, rows[u.id], today):
            mine = [r for r in rows[u.id] if r.leave_type_id == line["type_id"]]
            if not mine or (f.leave_type and line["code"] != f.leave_type):
                continue
            inside = [r for r in mine if f.start <= r.effective_on <= f.end]
            out.append(
                {
                    "user_id": u.id,
                    "employee_code": u.employee_code,
                    "name": u.name,
                    "department": u.branch,
                    "type": line["name"],
                    **{
                        k: float(sum(r.days for r in inside if r.kind in kinds)) for k, kinds in MOVES.items()
                    },
                    "balance": line["available"],
                }
            )
    return out


async def report(db: AsyncSession, f: Filters) -> dict:
    most = cfg().attendance.max_export_days
    if not 0 <= (f.end - f.start).days < most:
        raise AppError(
            422, "bad_dates", f"Pick an end date after the start date, at most {most} days.", {"max": most}
        )
    found = await db.scalars(select(LeaveType).order_by(LeaveType.sort_order, LeaveType.id))
    types = {t.code: t for t in found}
    return {"requests": await _requests(db, f, types), "balances": await _balances(db, f, types)}


def _workbook(data: dict) -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "Leave requests"
    requests = []
    for r in data["requests"]:
        split = r["split"] or {}
        requests.append(
            [r[k] or "—" for k in ("employee_code", "name", "department", "manager", "type")]
            + [r["start_date"].isoformat(), r["end_date"].isoformat()]
            + [(r["half"] or "—").replace("_", " ").capitalize(), r["status"].capitalize(), r["days"]]
            + [split.get(how, "—") for how in HOW]
        )
    write_sheet(ws, REQUEST_HEADS, requests, 12)
    keys = ("employee_code", "name", "department", "type", *MOVES, "balance")
    write_sheet(
        wb.create_sheet(title="Balances"), BALANCE_HEADS, [[b[k] for k in keys] for b in data["balances"]], 12
    )
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


async def excel(db: AsyncSession, f: Filters) -> io.BytesIO:
    return await asyncio.to_thread(_workbook, await report(db, f))
