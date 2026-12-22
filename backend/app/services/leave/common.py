"""What the leave files share: who decides, how a request reads, its days, and its link."""

from datetime import date

from sqlalchemy import and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.core.permissions import effective_permissions
from app.models.leave import LeaveRequest
from app.models.user import User
from app.services.calendar_service import CalendarService, holiday_set

HR = "leave.approve_hr"
KIND = "leave.request"


def is_hr(user: User) -> bool:
    return HR in effective_permissions(user)


async def manager_of(db: AsyncSession, req: LeaveRequest) -> User | None:
    """Who does the manager step now. None: nobody can, so it is HR's."""
    employee = await db.get(User, req.user_id)
    boss_id = req.manager_id or employee.reporting_to
    boss = await db.get(User, boss_id) if boss_id and boss_id != req.user_id else None
    return boss if boss and boss.status == "active" and visible(boss, "attendance") else None


def was_given(req: LeaveRequest, employee: User, user: User) -> bool:
    """HR gave this person the manager step, so the HR step is someone else's: else one person could give it to themselves
    (or to each other) and decide alone. The employee's own manager and admins may do both."""
    return req.manager_id == user.id and employee.reporting_to != user.id and user.role != "admin"


def at_manager():
    return and_(LeaveRequest.status == "pending", LeaveRequest.stage == "manager")


def leave_out(req: LeaveRequest, user_name: str, working_days: float | int) -> dict:
    return {
        "id": req.id,
        "user_id": req.user_id,
        "user_name": user_name,
        "leave_type": req.leave_type,
        "start_date": req.start_date.isoformat(),
        "end_date": req.end_date.isoformat(),
        "is_half_day": req.is_half_day,
        "half_day_session": req.half_day_session,
        "reason": req.reason,
        "status": req.status,
        "stage": req.stage,
        "working_days": working_days,
        "decided_by": req.decided_by,
        "decided_at": req.decided_at.isoformat() if req.decided_at else None,
        "rejection_reason": req.rejection_reason,
        "created_at": req.created_at.isoformat() if req.created_at else None,
    }


def check_dates(first: date, last: date) -> None:
    """Before anything counts these days: a mistyped year would keep the server busy for minutes."""
    if last < first:
        raise AppError(422, "bad_dates", "End date cannot be earlier than start date.")
    most, ahead = cfg().leave.max_request_days, cfg().leave.max_days_ahead
    if (last - first).days >= most:
        raise AppError(422, "too_long", f"One leave request can be at most {most} days long.", {"max": most})
    if (last - today_local()).days > ahead:
        raise AppError(422, "too_far", f"Leave can end at most {ahead} days from today.", {"max": ahead})


def dates(req: LeaveRequest) -> str:
    which = {"first_half": ", first half", "second_half": ", second half"}.get(req.half_day_session or "", "")
    half = f" (half day{which})" if req.is_half_day else ""
    if req.start_date == req.end_date:
        return f"{req.start_date:%d %b %Y}{half}"
    return f"{req.start_date:%d %b %Y} to {req.end_date:%d %b %Y}"


def link(req: LeaveRequest, step: str) -> str:
    """Names the request and the step: settling one never clears another's bell, and an old button can't decide the
    next step."""
    return f"/employee/leave-approvals?leave={req.id}&step={step}"


async def days_of(db: AsyncSession, reqs: list[LeaveRequest]) -> dict[int, float]:
    """Working days of each request (half a day = 0.5)."""
    if not reqs:
        return {}
    holidays = await holiday_set(db, min(r.start_date.year for r in reqs), max(r.end_date.year for r in reqs))
    return {
        r.id: 0.5
        if r.is_half_day
        else float(CalendarService.working_days_between(r.start_date, r.end_date, holidays))
        for r in reqs
    }
