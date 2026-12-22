"""Asking for leave, and one's own list. The two approvals: services/leave/approval.py."""

from datetime import date

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.leave import LeaveRequest
from app.models.user import User
from app.services import audit_service
from app.services.calendar_service import CalendarService, holiday_set
from app.services.leave import approval
from app.services.leave.approval import decide_leave  # noqa: F401  (its name before the split)

LOCK = 7401  # pg_advisory_xact_lock(LOCK, user id): this person's leave requests


async def request_leave(
    db: AsyncSession,
    user: User,
    leave_type: str,
    start_date: date,
    end_date: date,
    reason: str,
    is_half_day: bool = False,
    half_day_session: str | None = None,
) -> dict:
    if end_date < start_date:
        raise AppError(422, "bad_dates", "End date cannot be earlier than start date.")

    # One request of this person at a time, or a double tap saves the same leave twice (held until the commit)
    await db.execute(text("SELECT pg_advisory_xact_lock(:k, :u)"), {"k": LOCK, "u": user.id})
    # Check for overlapping pending or approved leave requests
    overlap = await db.scalar(
        select(LeaveRequest.id).where(
            LeaveRequest.user_id == user.id,
            LeaveRequest.status.in_(["pending", "approved"]),
            LeaveRequest.start_date <= end_date,
            LeaveRequest.end_date >= start_date,
        )
    )
    if overlap:
        raise AppError(
            409, "overlapping_leave", "You already have a pending or approved leave in this date range."
        )

    if is_half_day:
        if start_date != end_date:
            raise AppError(422, "bad_half_day", "Half-day leave must be for a single day.")
        sess = (half_day_session or "").strip().lower()
        if "first" in sess:
            half_day_session = "first_half"
        elif "second" in sess:
            half_day_session = "second_half"
        else:
            raise AppError(422, "bad_session", "Half-day session must be 'first_half' or 'second_half'.")
    else:
        half_day_session = None

    holidays = await holiday_set(db, start_date.year, end_date.year)
    raw_working_days = CalendarService.working_days_between(start_date, end_date, holidays)
    if raw_working_days == 0:
        raise AppError(
            422, "no_working_days", "The selected dates only contain holidays or non-working days."
        )

    working_days = 0.5 if is_half_day else float(raw_working_days)

    req = LeaveRequest(
        user_id=user.id,
        leave_type=leave_type.strip().lower(),
        start_date=start_date,
        end_date=end_date,
        is_half_day=is_half_day,
        half_day_session=half_day_session,
        reason=reason.strip(),
        status="pending",
    )
    db.add(req)
    await db.flush()

    audit_service.record(
        db,
        actor=user,
        action="leave.requested",
        entity_type="leave_request",
        entity_id=req.id,
        after={
            "leave_type": req.leave_type,
            "start_date": req.start_date.isoformat(),
            "end_date": req.end_date.isoformat(),
            "working_days": working_days,
            "is_half_day": is_half_day,
        },
    )
    await approval.start_step(db, req, user)
    await db.commit()
    return (await approval.shown(db, [req], user))[0]


async def my_leaves(db: AsyncSession, user: User) -> list[dict]:
    """My own requests, newest first, with their steps."""
    q = (
        select(LeaveRequest)
        .where(LeaveRequest.user_id == user.id)
        .order_by(LeaveRequest.id.desc())
        .limit(300)
    )
    return await approval.shown(db, list((await db.scalars(q)).all()), user)
