"""HR's view of everyone: balances, and who is away when. Never a reason: it may be about someone's health."""

from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config.ini import cfg
from app.models.leave import LeaveRequest
from app.models.leave_ledger import LeaveLedger, LeaveType
from app.models.user import User
from app.services.leave import ledger
from app.services.leave.common import days_of


async def departments(db: AsyncSession) -> list[str]:
    """The list from people.ini, and any other department somebody active still has."""
    used = await db.scalars(select(User.branch).where(User.status == "active", User.branch != "").distinct())
    known = list(cfg().people.departments)
    return known + sorted(set(used.all()) - set(known))


async def people(db: AsyncSession) -> list[dict]:
    """Everyone active with their balance per type."""
    types = list((await db.scalars(select(LeaveType).order_by(LeaveType.sort_order, LeaveType.id))).all())
    rows: dict[int, list[LeaveLedger]] = defaultdict(list)
    q = (
        select(LeaveLedger)
        .join(User, User.id == LeaveLedger.user_id)
        .where(User.status == "active")
        .order_by(LeaveLedger.id)
    )
    for r in await db.scalars(q):
        rows[r.user_id].append(r)
    today = today_local()
    return [
        {
            "id": u.id,
            "name": u.name,
            "employee_code": u.employee_code,
            "department": u.branch,
            "joined_on": u.joined_on,
            "manager_id": u.reporting_to,
            "balances": ledger.lines(types, rows[u.id], today),
        }
        for u in await db.scalars(select(User).where(User.status == "active").order_by(User.name))
    ]


async def calendar(
    db: AsyncSession, first: date, last: date, department: str = "", type_code: str = "", waiting: bool = True
) -> list[dict]:
    """Leave touching these days, approved (and still waiting), oldest start first."""
    q = (
        select(LeaveRequest, User.name, User.branch)
        .join(User, User.id == LeaveRequest.user_id)
        .where(
            LeaveRequest.status.in_(("approved", "pending") if waiting else ("approved",)),
            LeaveRequest.start_date <= last,
            LeaveRequest.end_date >= first,
        )
        .order_by(LeaveRequest.start_date, User.name)
    )
    if department:
        q = q.where(User.branch == department)
    if type_code:
        q = q.where(LeaveRequest.leave_type == type_code)
    found = (await db.execute(q)).all()
    names = dict((await db.execute(select(LeaveType.code, LeaveType.name))).all())
    days = await days_of(db, [r for r, _, _ in found])
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "name": name,
            "department": branch,
            "type": names.get(r.leave_type, r.leave_type),
            "start_date": r.start_date,
            "end_date": r.end_date,
            "is_half_day": r.is_half_day,
            "half_day_session": r.half_day_session,
            "status": r.status,
            "working_days": days[r.id],
        }
        for r, name, branch in found
    ]
