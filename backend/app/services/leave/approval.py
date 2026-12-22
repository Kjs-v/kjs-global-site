"""The two approvals of a leave request: the employee's manager, then HR (leave.approve_hr).

The manager is whoever the employee reports to NOW, unless HR gave the step to someone else (manager_id). No active
manager: the step is recorded as skipped and HR decides. Every decision names the step it is for, so a second click or
an old button never decides the next step. Reasons stay on the page: they may be about someone's health."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.core.modules import visible
from app.core.permissions import effective_permissions
from app.models.attendance import Attendance
from app.models.leave import LeaveApproval, LeaveRequest
from app.models.user import User
from app.services import audit_service, notification_service
from app.services.calendar_service import CalendarService, holiday_set
from app.services.leave.common import dates, days_of, leave_out, link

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


async def _mark_attendance(db: AsyncSession, req: LeaveRequest) -> None:
    """After HR's yes: the working days become leave (or half_day). A day with a punch is never touched."""
    holidays = await holiday_set(db, req.start_date.year, req.end_date.year)
    status = "half_day" if req.is_half_day else "leave"
    day = req.start_date
    while day <= req.end_date:
        if CalendarService.is_working_day(day, holidays):
            att = await db.scalar(
                select(Attendance).where(Attendance.user_id == req.user_id, Attendance.day == day)
            )
            if att is None:
                db.add(Attendance(user_id=req.user_id, day=day, status=status, source="leave"))
            elif att.check_in_at is None:
                att.status, att.source = status, "leave"
        day += timedelta(days=1)
    # "Receiving tasks" is NOT switched off: nothing switched it back on after the leave. Auto-assign skips anyone with
    # approved leave today instead.


async def decide_leave(
    db: AsyncSession,
    approver: User,
    leave_id: int,
    approve: bool,
    rejection_reason: str | None = None,
    step: str | None = None,
) -> dict:
    """`step`: the step the person saw (the API always sends it); None = the one it waits at."""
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
        await _finish(db, req, approver, approve, reason)
    await db.commit()
    return (await shown(db, [req], approver))[0]


async def _finish(db: AsyncSession, req: LeaveRequest, approver: User, approve: bool, reason: str) -> None:
    req.status = "approved" if approve else "rejected"
    req.decided_by, req.decided_at = approver.id, datetime.now(timezone.utc)
    if approve:
        await _mark_attendance(db, req)
    else:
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


def _at_manager():
    return and_(LeaveRequest.status == "pending", LeaveRequest.stage == "manager")


async def manager_changed(db: AsyncSession, actor: User | None, user_ids: list[int]) -> None:
    """These people report to someone else now: the new manager gets their waiting requests. The caller commits."""
    q = select(LeaveRequest).where(
        _at_manager(), LeaveRequest.manager_id.is_(None), LeaveRequest.user_id.in_(user_ids)
    )
    await _move(db, await _locked(db, q), actor)


async def approver_left(db: AsyncSession, actor: User | None, user_id: int) -> None:
    """This person was switched off: what waited for them goes to HR. The caller commits."""
    q = (
        select(LeaveRequest)
        .join(User, User.id == LeaveRequest.user_id)
        .where(_at_manager(), func.coalesce(LeaveRequest.manager_id, User.reporting_to) == user_id)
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


# ---------- Lists ----------
async def shown(db: AsyncSession, reqs: list[LeaveRequest], reader: User) -> list[dict]:
    """Each request with its steps so far, who it waits for, and what this reader may do with it."""
    if not reqs:
        return []
    ids = [r.id for r in reqs]
    people = {u.id: u for u in await db.scalars(select(User).where(User.id.in_({r.user_id for r in reqs})))}
    by, to = aliased(User), aliased(User)
    steps: dict[int, list[dict]] = {i: [] for i in ids}
    q = (
        select(LeaveApproval, by.name, to.name)
        .outerjoin(by, by.id == LeaveApproval.by_id)
        .outerjoin(to, to.id == LeaveApproval.to_id)
        .where(LeaveApproval.request_id.in_(ids))
        .order_by(LeaveApproval.id)
    )
    for a, by_name, to_name in (await db.execute(q)).all():
        steps[a.request_id].append(
            {
                "step": a.step,
                "decision": a.decision,
                "by": by_name,
                "to": to_name,
                "comment": a.comment,
                "at": a.created_at,
            }
        )
    days, hr, out = await days_of(db, reqs), is_hr(reader), []
    for r in reqs:
        waiting = r.status == "pending"
        boss = await manager_of(db, r) if waiting and r.stage == "manager" else None
        stage = "hr" if waiting and boss is None else r.stage  # a manager who left meanwhile: HR's already
        own_ok = r.user_id != reader.id or reader.role == "admin"
        mine = (
            reader.id in (boss.id, r.user_id) if boss else hr and not was_given(r, people[r.user_id], reader)
        )
        out.append(
            leave_out(r, people[r.user_id].name, days[r.id])
            | {
                "stage": stage,
                "steps": steps[r.id],
                "waiting_for": (boss.name if boss else "HR") if waiting else None,
                "can_decide": waiting and own_ok and mine,
                "can_reassign": waiting and boss is not None and hr and own_ok,
            }
        )
    return out


async def for_approver(db: AsyncSession, user: User) -> list[dict]:
    """The requests waiting for this person; for HR, also those still at the manager step (to reassign them)."""
    q = (
        select(LeaveRequest)
        .join(User, User.id == LeaveRequest.user_id)
        .where(LeaveRequest.status == "pending", User.status == "active")
        .order_by(LeaveRequest.start_date, LeaveRequest.id)
        .limit(300)
    )
    if not is_hr(user):
        q = q.where(_at_manager(), _boss_is(user))
    rows = await shown(db, list((await db.scalars(q)).all()), user)
    return [r for r in rows if r["can_decide"] or r["can_reassign"]]


def _boss_is(user: User):
    mine = func.coalesce(LeaveRequest.manager_id, User.reporting_to) == user.id
    return or_(mine, LeaveRequest.user_id == user.id) if user.role == "admin" else mine


async def waiting_count(db: AsyncSession, user: User) -> int:
    """How many wait for this person's yes or no (the 30-second check: the common answer is one cheap query)."""
    q = (
        select(LeaveRequest.id)
        .join(User, User.id == LeaveRequest.user_id)
        .where(LeaveRequest.status == "pending", User.status == "active")
        .limit(1)
    )
    if not is_hr(user):
        q = q.where(_at_manager(), _boss_is(user))
    if await db.scalar(q) is None:
        return 0
    return sum(1 for r in await for_approver(db, user) if r["can_decide"])
