"""Attendance regularization: missed-punch requests, the list of them, and approve / reject.

Moved out of attendance_service unchanged."""

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import hm, local_day, to_utc
from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.models.attendance import AttendancePunch, Regularization
from app.models.user import User
from app.services import (
    audit_service,
    break_service,
    meeting_service,
    monitoring_link_service,
    notification_service,
)
from app.services.attendance_service import _row_for_punch, _worked_seconds, punch_status


def _bell(reg: Regularization) -> str:
    return f"/admin/approvals?punch={reg.id}"  # names the request: settling one never clears another's bell


async def request_regularization(
    db: AsyncSession, user: User, day: date, check_in: str, check_out: str | None, reason: str
) -> Regularization:
    if day > local_day(datetime.now(timezone.utc)):
        raise AppError(422, "future_day", "You can't regularize a future day.")
    start = to_utc(day, check_in)
    end = to_utc(day, check_out) if check_out else None
    if end and end <= start:
        raise AppError(422, "bad_times", "Check-out must be after check-in.")
    dup = await db.scalar(
        select(Regularization.id).where(
            Regularization.user_id == user.id, Regularization.day == day, Regularization.status == "pending"
        )
    )
    if dup:
        raise AppError(409, "duplicate", "You already have a pending request for this day.")
    reg = Regularization(
        user_id=user.id, day=day, check_in_at=start, check_out_at=end, reason=reason.strip(), status="pending"
    )
    db.add(reg)
    await db.flush()
    audit_service.record(
        db,
        actor=user,
        action="regularization.requested",
        entity_type="regularization",
        entity_id=reg.id,
        after={"day": day.isoformat(), "in": check_in, "out": check_out},
    )
    who = set(await notification_service.users_with(db, "attendance.manage", "attendance")) - {user.id}
    notification_service.notify(
        db,
        who,
        "attendance.request",
        f"{user.name} asked to fix a missed punch: {day:%d %b %Y}",
        "Approve or reject it on the Approvals page.",
        _bell(reg),
    )
    await db.commit()
    return reg


def reg_out(r: Regularization, name: str) -> dict:
    return {
        "id": r.id,
        "user_id": r.user_id,
        "user_name": name,
        "day": r.day,
        "check_in": hm(r.check_in_at),
        "check_out": hm(r.check_out_at),
        "reason": r.reason,
        "status": r.status,
        "created_at": r.created_at,
    }


async def list_regularizations(
    db: AsyncSession, status: str | None = None, user_id: int | None = None
) -> list[dict]:
    q = (
        select(Regularization, User.name)
        .join(User, User.id == Regularization.user_id)
        .order_by(Regularization.id.desc())
    )
    if status:
        q = q.where(Regularization.status == status)
    if user_id:
        q = q.where(Regularization.user_id == user_id)
    return [reg_out(r, n) for r, n in (await db.execute(q.limit(200))).all()]


async def decide(db: AsyncSession, approver: User, reg_id: int, approve: bool) -> dict:
    # Locked: if two approvers click at the same moment, the second sees "already decided"
    reg = await get_or_404(
        db, Regularization, reg_id, "Request not found.", with_for_update=True, populate_existing=True
    )
    if reg.status != "pending":
        raise AppError(409, "already_decided", f"This request was already {reg.status}.")
    if reg.user_id == approver.id and approver.role != "admin":
        raise AppError(403, "own_request", "Someone else must approve your own request.")
    reg.status = "approved" if approve else "rejected"
    reg.decided_by, reg.decided_at = approver.id, datetime.now(timezone.utc)
    if approve:
        row = await _row_for_punch(db, reg.user_id, reg.day)
        punches = list(
            (
                await db.scalars(
                    select(AttendancePunch)
                    .where(AttendancePunch.attendance_id == row.id)
                    .order_by(AttendancePunch.punched_at, AttendancePunch.id)
                )
            ).all()
        )
        before = (
            {
                "in": hm(row.check_in_at),
                "out": hm(row.check_out_at),
                "hours": round((row.total_seconds or 0) / 3600, 2),
                "punches": [f"{p.punch_type} {hm(p.punched_at)}" for p in punches],
            }
            if row.check_in_at or punches
            else None
        )
        # A request fixes the day's first check-in and (if given) its last check-out. The punches in
        # between (breaks) stay, so the hours are still worked out from the real sessions. An empty
        # check-out means "keep my real check-out", never "erase it".
        bad = AppError(
            422,
            "bad_times",
            "These times don't fit this person's other punches that day. Ask them to send both times again.",
        )
        if not punches and row.check_in_at:  # an older row without punches: start from its own times
            for kind, at in (("in", row.check_in_at), ("out", row.check_out_at)):
                if at:
                    punches.append(
                        AttendancePunch(
                            attendance_id=row.id,
                            user_id=reg.user_id,
                            day=reg.day,
                            punch_type=kind,
                            punched_at=at,
                        )
                    )
                    db.add(punches[-1])
        first_in = next((p for p in punches if p.punch_type == "in"), None)
        if first_in is None:
            first_in = AttendancePunch(
                attendance_id=row.id,
                user_id=reg.user_id,
                day=reg.day,
                punch_type="in",
                punched_at=reg.check_in_at,
                notes="regularized",
            )
            db.add(first_in)
            punches.insert(0, first_in)
        else:
            first_in.punched_at = reg.check_in_at
        if reg.check_out_at:
            last = punches[-1]
            if last.punch_type == "out" and last is not first_in:
                last.punched_at = reg.check_out_at
            else:  # still checked in (or no check-out at all): the request closes the day
                last = AttendancePunch(
                    attendance_id=row.id,
                    user_id=reg.user_id,
                    day=reg.day,
                    punch_type="out",
                    punched_at=reg.check_out_at,
                    notes="regularized",
                )
                db.add(last)
                punches.append(last)
        times = [p.punched_at for p in punches]
        if times != sorted(times) or len(set(times)) != len(times):
            raise bad
        row.check_in_at = punches[0].punched_at
        row.check_out_at = punches[-1].punched_at if punches[-1].punch_type == "out" else None
        row.status, row.source = punch_status(row.check_in_at), "regularized"
        row.total_seconds = _worked_seconds(punches)
        await db.flush()
        await break_service.on_regularization(db, row, actor=approver)
        await meeting_service.on_regularization(db, row, actor=approver)
        # Only "close a day still open for monitoring" is sent; moved times are not (monitoring_link_service)
        await monitoring_link_service.on_regularization(db, reg.user_id, reg.day, row.check_out_at, reg.id)
        audit_service.record(
            db,
            actor=approver,
            action="attendance.regularized",
            entity_type="attendance",
            entity_id=f"{reg.user_id}:{reg.day.isoformat()}",
            before=before,
            after={
                "in": hm(row.check_in_at),
                "out": hm(row.check_out_at),
                "hours": round(row.total_seconds / 3600, 2),
            },
        )
    audit_service.record(
        db,
        actor=approver,
        action=f"regularization.{reg.status}",
        entity_type="regularization",
        entity_id=reg.id,
    )
    name = await db.scalar(select(User.name).where(User.id == reg.user_id))
    await notification_service.settle(
        db, "attendance.request", _bell(reg), f"{reg.status.capitalize()} by {approver.name}"
    )
    if reg.user_id != approver.id:
        notification_service.notify(
            db,
            [reg.user_id],
            "attendance.decided",
            f"Your missed punch for {reg.day:%d %b %Y} was {reg.status}",
            "",
            "/employee/attendance",
        )
    await notification_service.copy_to_admins(
        db,
        "attendance.decided",
        f"{name}'s missed punch for {reg.day:%d %b %Y} was {reg.status}",
        f"By {approver.name}.",
        "/admin/team-attendance",
        actor=approver.id,
        told=[reg.user_id],
    )
    await db.commit()
    return reg_out(reg, name or "")
