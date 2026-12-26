"""After a request was sent: cancelling it, changing its dates, a new holiday inside it, an employee who left.

Waiting: the employee cancels it at once. Approved: the employee asks, HR decides (its days and attendance go back).
New dates are a new request with its own two approvals; approved leave stays as it is until the new one is approved."""

from datetime import date, datetime, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.models.leave import LeaveApproval, LeaveDay, LeaveRequest
from app.models.user import User
from app.services import audit_service, notification_service
from app.services.leave import usage
from app.services.leave.common import HR, KIND, dates, is_hr, link
from app.services.leave.lists import shown

ASKED = "leave.cancel_request"  # its own kind: no Approve / Reject buttons in the bot chat


def _cancel_link(req: LeaveRequest) -> str:
    return f"/employee/leave-approvals?leave={req.id}&step=cancel"


async def _locked(db: AsyncSession, leave_id: int) -> LeaveRequest:
    return await get_or_404(
        db, LeaveRequest, leave_id, "Leave request not found.", with_for_update=True, populate_existing=True
    )


def _note(db: AsyncSession, req: LeaveRequest, decision: str, by: User | None, comment: str = "") -> None:
    db.add(
        LeaveApproval(
            request_id=req.id, step="cancel", decision=decision, by_id=by.id if by else None, comment=comment
        )
    )
    audit_service.record(  # never the comment: it may be about someone's health
        db,
        actor=by,
        action=f"leave.cancel_{decision}",
        entity_type="leave_request",
        entity_id=req.id,
        after={"status": req.status},
    )


async def withdraw(db: AsyncSession, req: LeaveRequest, by: User | None, comment: str = "") -> None:
    """A waiting request goes: its days are free again, nobody is asked any more. The caller commits."""
    req.status = "cancelled"
    await usage.release(db, req, by)
    await notification_service.settle(db, KIND, link(req, req.stage), "Cancelled")
    _note(db, req, "cancelled", by, comment)


async def own(db: AsyncSession, user: User, leave_id: int) -> LeaveRequest:
    req = await _locked(db, leave_id)
    if req.user_id != user.id:
        raise AppError(404, "not_found", "Leave request not found.")  # not theirs: don't say that it exists
    return req


async def cancel(db: AsyncSession, user: User, leave_id: int) -> dict:
    """My own: at once while it waits; approved leave asks HR."""
    req = await own(db, user, leave_id)
    if req.status == "pending":
        await withdraw(db, req, user)
    elif req.status != "approved":
        raise AppError(409, "already_decided", f"This leave request was already {req.status}.")
    elif req.cancel_asked_at:
        raise AppError(409, "already_asked", "You already asked HR to cancel this leave.")
    else:
        req.cancel_asked_at = datetime.now(timezone.utc)
        _note(db, req, "asked", user)
        who = set(await notification_service.users_with(db, HR, "attendance")) - {user.id}
        title = f"{user.name} asked to cancel approved leave: {dates(req)}"
        body = "Decide it on the Leave to approve page."
        notification_service.notify(db, who, ASKED, title, body, _cancel_link(req))
        await notification_service.copy_to_admins(
            db, ASKED, title, "Waiting for HR.", _cancel_link(req), actor=user.id, told=who
        )
    await db.commit()
    return (await shown(db, [req], user))[0]


async def decide_cancel(db: AsyncSession, hr: User, leave_id: int, approve: bool, reason: str) -> dict:
    """HR cancels approved leave (asked for by the employee, or not), or says no to being asked."""
    if not is_hr(hr):
        raise AppError(403, "forbidden", "This leave request is not yours to decide.")
    req = await _locked(db, leave_id)
    if req.user_id == hr.id and hr.role != "admin":  # admins may decide their own for now (22 Dec)
        raise AppError(403, "own_request", "Someone else must cancel your own approved leave.")
    if req.status != "approved" or (not approve and req.cancel_asked_at is None):
        raise AppError(409, "already_decided", "There is nothing to cancel any more. Load the page again.")
    if len(reason) < 3:
        raise AppError(422, "reason_needed", "Say why.")
    req.cancel_asked_at = None
    if approve:
        req.status = "cancelled"
        await usage.reverse(db, req, hr)
        await usage.clear_attendance(db, req)
    _note(db, req, "approved" if approve else "rejected", hr, reason)
    await notification_service.settle(db, ASKED, _cancel_link(req))
    said = "was cancelled" if approve else "stays: HR did not cancel it"
    if req.user_id != hr.id:
        notification_service.notify(
            db,
            [req.user_id],
            "leave.decided",
            f"Your leave {said}: {dates(req)}",
            "Open Attendance to read why.",
            "/employee/attendance",
        )
    name = await db.scalar(select(User.name).where(User.id == req.user_id))
    await notification_service.copy_to_admins(
        db,
        "leave.decided",
        f"{name}'s leave {said}: {dates(req)}",
        f"By {hr.name}.",
        "/admin/team-attendance",
        actor=hr.id,
        told=[req.user_id],
    )
    await db.commit()
    return (await shown(db, [req], hr))[0]


# ---------- Not asked for by the employee ----------
async def employee_left(db: AsyncSession, actor: User | None, user_id: int) -> None:
    """Switched off: what still waits is cancelled, its days are free again. The caller commits."""
    q = (
        select(LeaveRequest)
        .where(LeaveRequest.user_id == user_id, LeaveRequest.status == "pending")
        .order_by(LeaveRequest.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    for req in (await db.scalars(q)).all():
        await withdraw(db, req, actor, "Account switched off")


def _approved_on(day: date):
    return (
        select(LeaveRequest)
        .where(
            LeaveRequest.status == "approved", LeaveRequest.start_date <= day, LeaveRequest.end_date >= day
        )
        .order_by(LeaveRequest.id)
    )


async def lock_for_holidays(db: AsyncSession, days: list[date]) -> None:
    """Many holidays in one save: every approved leave they touch is locked first, before any balance. Locked day by
    day, a leave being cancelled right now could wait for our balance lock while we wait for its leave (a deadlock)."""
    inside = [
        and_(LeaveRequest.start_date <= d, LeaveRequest.end_date >= d) for d in days if d.weekday() != 6
    ]
    if inside:
        q = select(LeaveRequest.id).where(LeaveRequest.status == "approved", or_(*inside))
        await db.execute(q.order_by(LeaveRequest.id).with_for_update())


async def holiday_added(db: AsyncSession, actor: User, day: date) -> None:
    """A holiday inside approved leave: that day is given back. Waiting requests are worked out again at HR's yes. The
    caller commits, with the holiday."""
    if day.weekday() == 6:
        return  # a Sunday: it was never counted
    q = _approved_on(day).with_for_update().execution_options(populate_existing=True)
    for req in (await db.scalars(q)).all():
        await usage.reverse(db, req, actor, day)
        await usage.clear_attendance(db, req, day)
        given = False
        for d in (
            await db.scalars(select(LeaveDay).where(LeaveDay.request_id == req.id, LeaveDay.day == day))
        ).all():
            given = given or d.how in ("paid", "advance")
            await db.delete(d)
        if given:
            title = f"{day:%d %b %Y} became a holiday: it is back in your leave balance"
            notification_service.notify(db, [req.user_id], "leave.holiday", title, "", "/employee/attendance")


async def holiday_removed(db: AsyncSession, actor: User, day: date) -> None:
    """A working day again inside approved leave: it shows as leave again (not absent). HR looks at the balance, nothing is
    taken by itself. The caller commits."""
    q = _approved_on(day).with_for_update().execution_options(populate_existing=True)
    reqs = (await db.scalars(q)).all()
    if day.weekday() == 6 or not reqs:
        return
    for req in reqs:
        await usage.mark_day(db, req, day)
    who = set(await notification_service.users_with(db, HR, "attendance"))
    names = await notification_service.names_of(db, {r.user_id for r in reqs})
    title = f"{day:%d %b %Y} is a working day again, inside approved leave"
    body = f"On leave that day: {names}. Nothing was taken from their balance: adjust it if needed."
    notification_service.notify(db, who, "leave.holiday", title, body, "/employee/leave-approvals")
