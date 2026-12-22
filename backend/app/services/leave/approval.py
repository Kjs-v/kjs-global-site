"""The two approvals of a leave request: the employee's manager, then HR (leave.approve_hr).

The manager is whoever the employee reports to NOW, unless HR gave the step to someone else (manager_id). No active
manager: the step is recorded as skipped and HR decides. Every decision names the step it is for, so a second click or
an old button never decides the next step. Reasons stay on the page: they may be about someone's health."""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.core.modules import visible
from app.models.leave import LeaveApproval, LeaveRequest
from app.models.user import User
from app.services import audit_service, notification_service
from app.services.leave import usage
from app.services.leave.common import HR, KIND, at_manager, dates, is_hr, link, manager_of, was_given
from app.services.leave.lists import shown


def _skip(db: AsyncSession, req: LeaveRequest) -> None:
    req.stage = "hr"
    db.add(LeaveApproval(request_id=req.id, step="manager", decision="skipped", comment="No manager"))


async def start_step(db: AsyncSession, req: LeaveRequest, actor: User | None) -> None:
    """Rings whoever decides the request's step now (skipping a manager step nobody can do). The caller commits."""
    boss = await manager_of(db, req) if req.stage == "manager" else None
    if req.stage == "manager" and boss is None:
        _skip(db, req)
    who = {boss.id} if boss else set(await notification_service.users_with(db, HR, "attendance"))
    who -= {req.user_id}
    employee = await db.get(User, req.user_id)
    if (
        boss is None
        and req.manager_id in who
        and was_given(req, employee, await db.get(User, req.manager_id))
    ):
        who -= {req.manager_id}
    title = f"{employee.name} asked for leave: {dates(req)}"
    body = "Approve or reject it on the Leave to approve page."
    notification_service.notify(db, who, KIND, title, body, link(req, req.stage))
    await notification_service.copy_to_admins(
        db,
        KIND,
        title,
        f"Waiting for {boss.name}." if boss else "Waiting for HR.",
        link(req, req.stage),
        actor=actor.id if actor else None,
        told=who | {req.user_id},
    )


async def decide_leave(
    db: AsyncSession,
    approver: User,
    leave_id: int,
    approve: bool,
    rejection_reason: str | None = None,
    step: str | None = None,
    unpaid: Decimal | None = None,
    advance: Decimal | None = None,
) -> dict:
    """`step`: the step the person saw (the API always sends it); None = the one it waits at.
    unpaid / advance: how HR splits the days the balance does not cover (usage.settle)."""
    req = await get_or_404(
        db, LeaveRequest, leave_id, "Leave request not found.", with_for_update=True, populate_existing=True
    )
    boss = await manager_of(db, req)
    own = req.user_id == approver.id
    if own and approver.role != "admin":  # admins may decide their own for now (22 Dec)
        raise AppError(403, "own_request", "Someone else must approve your own leave request.")
    may = {"manager": own or (boss is not None and boss.id == approver.id), "hr": is_hr(approver)}
    if not (may[step] if step else any(may.values())):
        raise AppError(403, "forbidden", "This leave request is not yours to decide.")
    if req.status != "pending":
        raise AppError(409, "already_decided", f"This leave request was already {req.status}.")
    if req.stage == "manager" and boss is None:
        _skip(db, req)
    step = step or req.stage
    if step != req.stage:
        why = "is waiting for the manager first" if req.stage == "manager" else "is with HR now"
        raise AppError(409, "other_step", f"This leave request {why}. Load the page again.")
    if not may[step]:
        raise AppError(403, "forbidden", "This leave request is not yours to decide.")
    if step == "hr" and was_given(req, await db.get(User, req.user_id), approver):
        raise AppError(
            403, "did_first_step", "HR gave you the manager's step, so someone else must do the HR step."
        )
    reason = (rejection_reason or "").strip()
    if not approve and len(reason) < 3:
        raise AppError(422, "reason_needed", "Say why you are rejecting it.")

    db.add(
        LeaveApproval(
            request_id=req.id,
            step=step,
            decision="approved" if approve else "rejected",
            by_id=approver.id,
            comment="" if approve else reason[:300],
        )
    )
    audit_service.record(
        db,
        actor=approver,
        action=f"leave.{'approved' if approve else 'rejected'}",
        entity_type="leave_request",
        entity_id=req.id,
        after={"step": step},
    )
    word = "Approved" if approve else "Rejected"
    await notification_service.settle(db, KIND, link(req, step), f"{word} by {approver.name}")
    if approve and step == "manager":
        req.stage = "hr"
        await start_step(db, req, approver)
    else:
        await _finish(db, req, approver, approve, reason, unpaid, advance)
    await db.commit()
    return (await shown(db, [req], approver))[0]


async def _finish(
    db: AsyncSession,
    req: LeaveRequest,
    approver: User,
    approve: bool,
    reason: str,
    unpaid: Decimal | None,
    advance: Decimal | None,
) -> None:
    req.status = "approved" if approve else "rejected"
    req.decided_by, req.decided_at = approver.id, datetime.now(timezone.utc)
    if approve:
        old = await usage.replaced(db, req)
        await usage.settle(db, req, old, approver, unpaid, advance)
        if old:  # the dates changed: the new ones take the place of the old, in one go
            await usage.clear_attendance(db, old)
            old.status = "cancelled"
            db.add(LeaveApproval(request_id=old.id, step="hr", decision="replaced", by_id=approver.id))
        await usage.mark_attendance(db, req)
    else:
        await usage.release(db, req, approver)
        req.rejection_reason = reason[:255]
    if req.user_id != approver.id:
        notification_service.notify(
            db,
            [req.user_id],
            "leave.decided",
            f"Your leave was {req.status}: {dates(req)}",
            "" if approve else "Open Attendance to read why.",
            "/employee/attendance",
        )
    name = await db.scalar(select(User.name).where(User.id == req.user_id))
    await notification_service.copy_to_admins(
        db,
        "leave.decided",
        f"{name}'s leave was {req.status}: {dates(req)}",
        f"By {approver.name}.",
        "/admin/team-attendance",
        actor=approver.id,
        told=[req.user_id],
    )


# ---------- The manager step moves ----------
async def _locked(db: AsyncSession, q) -> list[LeaveRequest]:
    """Locked and as saved now: one decided at this very moment is left out, never moved back."""
    q = q.order_by(LeaveRequest.id).with_for_update(of=LeaveRequest).execution_options(populate_existing=True)
    return list((await db.scalars(q)).all())


async def _move(db: AsyncSession, reqs: list[LeaveRequest], actor: User | None) -> None:
    for req in reqs:
        boss = await manager_of(db, req)
        done = f"Moved to {boss.name if boss else 'HR'}"
        await notification_service.settle(db, KIND, link(req, "manager"), done)
        await start_step(db, req, actor)


async def manager_changed(db: AsyncSession, actor: User | None, user_ids: list[int]) -> None:
    """These people report to someone else now: the new manager gets their waiting requests. The caller commits."""
    q = select(LeaveRequest).where(
        at_manager(), LeaveRequest.manager_id.is_(None), LeaveRequest.user_id.in_(user_ids)
    )
    await _move(db, await _locked(db, q), actor)


async def approver_left(db: AsyncSession, actor: User | None, user_id: int) -> None:
    """This person was switched off: what waited for them goes to HR. The caller commits."""
    q = (
        select(LeaveRequest)
        .join(User, User.id == LeaveRequest.user_id)
        .where(at_manager(), func.coalesce(LeaveRequest.manager_id, User.reporting_to) == user_id)
    )
    await _move(db, await _locked(db, q), actor)


async def reassign(db: AsyncSession, hr: User, leave_id: int, user_id: int, reason: str) -> dict:
    """The manager is away: HR gives the manager step to someone else, saying why."""
    req = await get_or_404(
        db, LeaveRequest, leave_id, "Leave request not found.", with_for_update=True, populate_existing=True
    )
    if req.status != "pending" or req.stage != "manager":
        raise AppError(409, "other_step", "This request is not waiting for a manager any more.")
    if req.user_id == hr.id and hr.role != "admin":
        raise AppError(403, "own_request", "Someone else must do this for your own leave request.")
    to = await db.get(User, user_id)
    if to is None or to.status != "active" or to.id == req.user_id or not visible(to, "attendance"):
        raise AppError(422, "bad_user", "Pick another active colleague.")
    before = await manager_of(db, req)
    if before and before.id == to.id:
        raise AppError(422, "same_person", f"It is already waiting for {to.name}.")
    req.manager_id = to.id
    db.add(
        LeaveApproval(
            request_id=req.id, step="manager", decision="reassigned", by_id=hr.id, to_id=to.id, comment=reason
        )
    )
    audit_service.record(
        db,
        actor=hr,
        action="leave.reassigned",
        entity_type="leave_request",
        entity_id=req.id,
        before={"manager_id": before.id if before else None},
        after={"manager_id": to.id},
    )
    await db.flush()
    await _move(db, [req], hr)
    await db.commit()
    return (await shown(db, [req], hr))[0]
