"""The lists of leave requests: my own, and what waits for me."""

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.file import StoredFile
from app.models.leave import LeaveApproval, LeaveRequest
from app.models.leave_ledger import LeaveType
from app.models.user import User
from app.services.leave import usage
from app.services.leave.common import at_manager, days_of, is_hr, leave_out, manager_of, was_given


async def _documents(db: AsyncSession, ids: list[int]) -> dict[int, int]:
    q = (
        select(StoredFile.owner_id, func.count())
        .where(
            StoredFile.owner_type == "leave",
            StoredFile.owner_id.in_([str(i) for i in ids]),
            StoredFile.deleted_at.is_(None),
        )
        .group_by(StoredFile.owner_id)
    )
    return {int(i): n for i, n in (await db.execute(q)).all()}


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
    days, split, hr, out = await days_of(db, reqs), await usage.split_of(db, reqs), is_hr(reader), []
    types = {t.code: t for t in await db.scalars(select(LeaveType))}
    documents = await _documents(db, ids)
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
            | (split.get(r.id) or {})
            | {
                "stage": stage,
                "type_name": types[r.leave_type].name if r.leave_type in types else r.leave_type,
                "needs_document": r.leave_type in types and types[r.leave_type].needs_document,
                "documents": documents.get(r.id, 0),
                "replaces_id": r.replaces_id,
                "cancel_asked": r.cancel_asked_at is not None and r.status == "approved",
                "can_cancel": r.user_id == reader.id
                and (waiting or (r.status == "approved" and r.cancel_asked_at is None)),
                "can_decide_cancel": r.status == "approved" and hr and own_ok,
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
        .where(_open(is_hr(user)), User.status == "active")
        .order_by(LeaveRequest.start_date, LeaveRequest.id)
        .limit(300)
    )
    if not is_hr(user):
        q = q.where(at_manager(), _boss_is(user))
    rows = await shown(db, list((await db.scalars(q)).all()), user)
    return [r for r in rows if r["can_decide"] or r["can_reassign"] or r["cancel_asked"]]


def _open(hr: bool):
    """Waiting for a decision; for HR also approved leave its employee asked to cancel."""
    asked = and_(LeaveRequest.status == "approved", LeaveRequest.cancel_asked_at.is_not(None))
    return or_(LeaveRequest.status == "pending", asked) if hr else LeaveRequest.status == "pending"


def _boss_is(user: User):
    mine = func.coalesce(LeaveRequest.manager_id, User.reporting_to) == user.id
    return or_(mine, LeaveRequest.user_id == user.id) if user.role == "admin" else mine


async def waiting_count(db: AsyncSession, user: User) -> int:
    """How many wait for this person's yes or no (the 30-second check: the common answer is one cheap query)."""
    q = (
        select(LeaveRequest.id)
        .join(User, User.id == LeaveRequest.user_id)
        .where(_open(is_hr(user)), User.status == "active")
        .limit(1)
    )
    if not is_hr(user):
        q = q.where(at_manager(), _boss_is(user))
    if await db.scalar(q) is None:
        return 0
    return sum(
        1
        for r in await for_approver(db, user)
        if r["can_decide"] or (r["cancel_asked"] and r["can_decide_cancel"])
    )


async def mine(db: AsyncSession, user: User) -> list[dict]:
    """My own requests, newest first, with their steps."""
    q = (
        select(LeaveRequest)
        .where(LeaveRequest.user_id == user.id)
        .order_by(LeaveRequest.id.desc())
        .limit(300)
    )
    return await shown(db, list((await db.scalars(q)).all()), user)
