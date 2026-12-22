"""Asking for leave, and for other dates. The two approvals: services/leave/approval.py."""

from datetime import date

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.errors import AppError
from app.models.leave import LeaveRequest
from app.models.leave_ledger import LeaveType
from app.models.user import User
from app.services import audit_service
from app.services.calendar_service import CalendarService, holiday_set
from app.services.leave import approval, changes, usage
from app.services.leave.approval import decide_leave  # noqa: F401  (its name before the split)
from app.services.leave.common import check_dates
from app.services.leave.lists import shown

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
    replaces: int | None = None,
) -> dict:
    """replaces: the request whose dates this one changes. While that one waits, it is cancelled now; approved leave
    stays until this one is approved."""
    check_dates(start_date, end_date)

    # One request of this person at a time, or a double tap saves the same leave twice (held until the commit)
    await db.execute(text("SELECT pg_advisory_xact_lock(:k, :u)"), {"k": LOCK, "u": user.id})
    await _check_type(db, user, leave_type.strip().lower(), start_date, is_half_day)
    old = await _to_replace(db, user, replaces) if replaces else None
    # Check for overlapping pending or approved leave requests
    overlap = await db.scalar(
        select(LeaveRequest.id).where(
            LeaveRequest.user_id == user.id,
            LeaveRequest.status.in_(["pending", "approved"]),
            LeaveRequest.start_date <= end_date,
            LeaveRequest.end_date >= start_date,
            LeaveRequest.id != (old.id if old else 0),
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
        replaces_id=old.id if old else None,
    )
    db.add(req)
    await db.flush()
    await usage.reserve(db, req, old)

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
    return (await shown(db, [req], user))[0]


async def _check_type(db: AsyncSession, user: User, code: str, start: date, half: bool) -> None:
    kind = await usage.type_of(db, code)
    if kind is None or kind.archived:
        raise AppError(422, "bad_type", "Pick a leave type from the list.")
    why = why_not(kind, user, start)
    if why:
        raise AppError(422, "type_not_for_you", why)
    if half and not kind.half_day:
        raise AppError(422, "no_half_day", f"{kind.name} can't be taken as half days.")


def why_not(kind: LeaveType, user: User, on: date) -> str | None:
    """Why this person can't use this type on that day (HR's rules on the type); None = they can."""
    if kind.departments and (user.branch or "") not in kind.departments:
        return f"{kind.name} is not for your department."
    if kind.min_service_months:
        joined = user.joined_on
        months = (
            (on.year - joined.year) * 12 + on.month - joined.month - (on.day < joined.day) if joined else 0
        )
        if months < kind.min_service_months:
            return f"{kind.name} starts after {kind.min_service_months} months of service."
    return None


async def types_for(db: AsyncSession, user: User) -> list[dict]:
    """The types this person may ask for now (the form's list)."""
    q = select(LeaveType).where(LeaveType.archived.is_(False)).order_by(LeaveType.sort_order, LeaveType.id)
    return [
        {
            "code": t.code,
            "name": t.name,
            "paid": t.paid,
            "half_day": t.half_day,
            "needs_document": t.needs_document,
        }
        for t in await db.scalars(q)
        if why_not(t, user, today_local()) is None
    ]


async def _to_replace(db: AsyncSession, user: User, leave_id: int) -> LeaveRequest | None:
    """The approved leave to replace; None when it still waited (it is cancelled here). New dates that were still waiting
    themselves: the newest ones take their place, for the same approved leave."""
    old = await changes.own(db, user, leave_id)
    if old.status == "pending":
        await changes.withdraw(db, old, user, "New dates")
        if old.replaces_id is None:
            return None
        await db.flush()
        old = await changes.own(db, user, old.replaces_id)
        if old.status != "approved":
            return None  # cancelled meanwhile: these are simply new dates
    if old.status != "approved":
        raise AppError(409, "already_decided", f"This leave request was already {old.status}.")
    if old.cancel_asked_at:
        raise AppError(409, "already_asked", "You asked HR to cancel this leave: wait for the answer first.")
    waiting = select(LeaveRequest.id).where(
        LeaveRequest.replaces_id == old.id, LeaveRequest.status == "pending"
    )
    if await db.scalar(waiting):
        raise AppError(409, "change_waiting", "New dates for this leave are already waiting for approval.")
    return old
