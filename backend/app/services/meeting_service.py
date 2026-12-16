"""Meetings, online and offline: start, end with the minutes of meeting (MoM), and closing one left open.

In a meeting the laptop is not tracked and never locks, and the monitoring server counts the time as productive:
it is sent there as a break of type "meeting" (monitoring_link_service.on_break_start). Work hours don't change.
A meeting is not a break: it does not use the day's break time, and a break and a meeting can't run together.

Starting needs the `meetings` area and an open check-in. Ending and writing the MoM never do: nobody may get stuck
in a meeting. Past approval_after_minutes the manager (the admins if there is none) approves it; rejected = the
meeting ends at that mark. Check-out ends a meeting too; its MoM is then still to be written (mom empty), as for a
meeting made from a laptop unlock approved as a meeting or client visit.
Lock order, always: the attendance row, then the break, then the meeting, then monitoring_link_service's lock.
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.attendance import Attendance
from app.models.meetings import KINDS, Meeting
from app.models.user import User
from app.services import audit_service, break_service, monitoring_link_service, notification_service

log = logging.getLogger(__name__)

PAGE = "/employee/meetings"
KIND_NAMES = {"online": "Online", "office": "Offline, in the office", "outside": "Offline, outside"}
DECISIONS = ("approved", "rejected")


# ---------- Reading ----------
async def open_meeting(db: AsyncSession, user_id: int, lock: bool = False) -> Meeting | None:
    q = select(Meeting).where(Meeting.user_id == user_id, Meeting.ended_at.is_(None))
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(q)


async def current(db: AsyncSession, user_id: int, now: datetime) -> Meeting | None:
    """The meeting this person is in right now. One left open on an earlier day is not: the next check-in closes it."""
    m = await open_meeting(db, user_id)
    if m is None:
        return None
    row = await break_service._open_day(db, user_id, now, lock=False)
    if (row is not None and row.id == m.attendance_id) or await break_service._still_at_work(db, m, now):
        return m
    return None


async def lock_open_meeting(db: AsyncSession, user_id: int) -> Meeting | None:
    """The open meeting, locked in the lock order (its attendance row first)."""
    m = await open_meeting(db, user_id)
    if m is None:
        return None
    if m.attendance_id is not None:
        await db.execute(select(Attendance.id).where(Attendance.id == m.attendance_id).with_for_update())
    return await open_meeting(db, user_id, lock=True)


def _cap(m: Meeting) -> datetime:
    """Where a rejected meeting ends: the approval mark."""
    return m.started_at + timedelta(minutes=cfg().meetings.approval_after_minutes)


def counted_end(m: Meeting, now: datetime) -> datetime:
    """The end that counts: now for one still open; never past the approval mark once rejected."""
    end = m.ended_at or now
    return min(end, _cap(m)) if m.approval == "rejected" else end


# ---------- Writing ----------
def close(db: AsyncSession, m: Meeting, at: datetime, source: str, actor: User | None) -> None:
    m.ended_at, m.end_source = max(at, m.started_at), source
    audit_service.record(
        db,
        actor=actor,
        action="attendance.meeting_end",
        entity_type="meeting",
        entity_id=m.id,
        after={"at": m.ended_at.isoformat(), "source": source},
    )


def _text(value: str | None, field: str, low: int, high: int) -> str:
    value = (value or "").replace("\x00", "").strip()
    if len(value) < low:
        if field == "mom":
            raise AppError(
                422, "mom_too_short", f"Please write the minutes of the meeting (at least {low} characters)."
            )
        raise AppError(422, f"{field}_missing", "Please say what the meeting is about, or with whom.")
    if len(value) > high:
        raise AppError(422, f"{field}_too_long", f"Please keep it under {high} characters.")
    return value


def _mom(value: str | None) -> str:
    c = cfg().meetings
    return _text(value, "mom", max(c.mom_min_chars, 1), c.mom_max_chars)


def _wait(since: datetime | None, now: datetime) -> None:
    if since is not None and now - since < timedelta(seconds=cfg().meetings.click_wait_seconds):
        raise AppError(409, "too_soon", "Please wait a few seconds and try again.")


async def start(db: AsyncSession, user: User, kind: str, title: str, now: datetime | None = None) -> Meeting:
    if kind not in KINDS:
        raise AppError(422, "bad_kind", "Choose online, offline in the office, or offline outside.")
    title = _text(title, "title", 1, cfg().meetings.title_max)
    row = await break_service._open_day(db, user.id, now or datetime.now(timezone.utc))
    now = now or datetime.now(timezone.utc)  # after the lock: never earlier than what we waited for
    if row is None:
        raise AppError(409, "not_checked_in", "Please check in first.")
    b = await break_service.open_break(db, user.id, lock=True)
    if b is not None:
        if b.attendance_id == row.id:
            raise AppError(409, "on_break", "You are on a break. End the break first.")
        break_service.close(db, b, await break_service._forgotten_end(db, b, now), "auto", user)
    m = await open_meeting(db, user.id, lock=True)
    if m is not None:
        if m.attendance_id == row.id:
            raise AppError(409, "already_in_meeting", "You are already in a meeting.")
        close(
            db, m, await break_service._forgotten_end(db, m, now), "auto", user
        )  # left open on an earlier day
    await db.flush()
    _wait(
        await db.scalar(
            select(Meeting.ended_at)
            .where(Meeting.user_id == user.id, Meeting.attendance_id == row.id)
            .order_by(Meeting.started_at.desc(), Meeting.id.desc())
            .limit(1)
        ),
        now,
    )
    m = Meeting(user_id=user.id, attendance_id=row.id, kind=kind, title=title, started_at=now)
    try:
        async with db.begin_nested():
            db.add(m)
    except IntegrityError:  # uq_meetings_one_open: another tab was a moment faster
        raise AppError(409, "already_in_meeting", "You are already in a meeting.")
    # same transaction: no meeting without its event
    await monitoring_link_service.on_break_start(db, user.id, now, monitoring_link_service.MEETING)
    audit_service.record(
        db,
        actor=user,
        action="attendance.meeting_start",
        entity_type="meeting",
        entity_id=m.id,
        after={"at": now.isoformat(), "kind": kind, "title": title},
    )
    await db.commit()
    return m


async def end(db: AsyncSession, user: User, mom: str | None, now: datetime | None = None) -> Meeting:
    mom = _mom(mom)  # checked first: a short MoM changes nothing
    row = await break_service._open_day(db, user.id, now or datetime.now(timezone.utc))  # its lock first
    now = now or datetime.now(timezone.utc)
    m = await open_meeting(db, user.id, lock=True)
    if m is None:
        raise AppError(409, "not_in_meeting", "You are not in a meeting.")
    if (row is None or m.attendance_id != row.id) and not await break_service._still_at_work(db, m, now):
        # Left open: its check-in is no longer open. Nothing is sent: a break_end would start monitoring again.
        close(db, m, await break_service._forgotten_end(db, m, now), "auto", user)
    else:
        _wait(m.started_at, now)
        close(db, m, now, "button", user)
        await db.flush()
        await monitoring_link_service.on_break_end(db, user.id, now)
    m.mom, m.mom_at = mom, now
    await db.commit()
    return m


async def write_mom(db: AsyncSession, user: User, meeting_id: int, mom: str | None) -> Meeting:
    """The MoM of a meeting that ended without one (check-out, auto, unlock). Only by the person, only once."""
    mom = _mom(mom)
    m = await db.scalar(
        select(Meeting)
        .where(Meeting.id == meeting_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if m is None or m.user_id != user.id:
        raise AppError(404, "not_found", "Meeting not found.")
    if m.ended_at is None:
        raise AppError(409, "still_open", "End the meeting to write its minutes.")
    if m.mom:
        raise AppError(409, "mom_written", "The minutes of this meeting are written already.")
    m.mom, m.mom_at = mom, datetime.now(timezone.utc)
    audit_service.record(
        db, actor=user, action="attendance.meeting_mom", entity_type="meeting", entity_id=m.id, after={}
    )
    await db.commit()
    return m


async def on_check_out(db: AsyncSession, user: User, row: Attendance, now: datetime) -> None:
    """Called by attendance_service.check_out, inside its transaction: checking out ends the meeting (MoM to do)."""
    m = await open_meeting(db, user.id, lock=True)
    if m is None:
        return
    if m.attendance_id == row.id:
        close(db, m, now, "check_out", user)
    else:
        close(db, m, await break_service._forgotten_end(db, m, now), "auto", user)


async def on_check_in(db: AsyncSession, user: User, now: datetime) -> None:
    """Called by attendance_service.check_in, inside its transaction: a meeting left open on an earlier day ends."""
    m = await open_meeting(db, user.id, lock=True)
    if m is not None:
        close(db, m, await break_service._forgotten_end(db, m, now), "auto", user)


async def on_regularization(
    db: AsyncSession, row: Attendance, actor: User, now: datetime | None = None
) -> None:
    """Called when a fix is approved (the row is locked): a day it closes has no open meeting."""
    now = now or datetime.now(timezone.utc)
    if row.check_out_at is None or row.check_out_at > now:
        return
    m = await db.scalar(
        select(Meeting)
        .where(Meeting.attendance_id == row.id, Meeting.ended_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if m is not None:
        close(db, m, row.check_out_at, "auto", actor)


# ---------- Approval past approval_after_minutes ----------
async def _may_decide(db: AsyncSession, actor: User, m: Meeting) -> bool:
    if actor.id == m.user_id:
        return False
    if actor.role == "admin":
        return True
    return await db.scalar(select(User.reporting_to).where(User.id == m.user_id)) == actor.id


async def decide(
    db: AsyncSession,
    actor: User,
    meeting_id: int,
    decision: str,
    comment: str | None,
    now: datetime | None = None,
) -> Meeting:
    if decision not in DECISIONS:
        raise AppError(422, "bad_decision", "Approve or reject.")
    comment = (comment or "").replace("\x00", "").strip()[:500] or None
    first = await db.get(Meeting, meeting_id)
    if first is None or not await _may_decide(db, actor, first):
        raise AppError(404, "not_found", "Meeting not found.")
    now = now or datetime.now(timezone.utc)
    row = await break_service._open_day(db, first.user_id, now)  # lock order: the attendance row first
    m = await db.scalar(
        select(Meeting)
        .where(Meeting.id == meeting_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if m is None or m.approval != "pending":
        raise AppError(409, "already_decided", "This meeting was decided already.")
    m.approval, m.decided_by, m.decided_at, m.decision_comment = decision, actor.id, now, comment
    if decision == "rejected" and m.ended_at is None:
        # Ends at the approval mark; the time after it is normal working time again (monitoring starts now)
        live = (row is not None and row.id == m.attendance_id) or await break_service._still_at_work(
            db, m, now
        )
        close(db, m, _cap(m), "rejected", actor)
        await db.flush()
        if live:
            await monitoring_link_service.on_break_end(db, m.user_id, max(_cap(m), m.started_at))
    audit_service.record(
        db,
        actor=actor,
        action=f"attendance.meeting_{decision}",
        entity_type="meeting",
        entity_id=m.id,
        after={"comment": comment},
    )
    mins = cfg().meetings.approval_after_minutes
    notification_service.notify(
        db,
        [m.user_id],
        "attendance.meeting_decision",
        f'Your meeting "{m.title[:60]}" was {decision}',
        (comment or "")
        if decision == "approved"
        else f"Only the first {mins} minutes count as a meeting. {comment or ''}".strip(),
        PAGE,
    )
    await db.commit()
    return m


# The jobs and the lists are in app/services/meetings/ (file size). Imported last: they use the names above, and
# importing them here registers the jobs.
from app.services.meetings.jobs import ask_approval, from_unlocks, remind_mom  # noqa: E402
from app.services.meetings.lists import listing, minutes  # noqa: E402

__all__ = ["ask_approval", "from_unlocks", "listing", "minutes", "remind_mom"]
