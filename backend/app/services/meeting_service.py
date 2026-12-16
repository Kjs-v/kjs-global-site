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
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.jobs.runner import job
from app.models.attendance import Attendance
from app.models.meetings import KINDS, Meeting
from app.models.user import User
from app.services import audit_service, break_service, monitoring_link_service, notification_service

log = logging.getLogger(__name__)

PAGE = "/employee/meetings"
KIND_NAMES = {"online": "Online", "office": "Offline, in the office", "outside": "Offline, outside"}
DECISIONS = ("approved", "rejected")
LIST_MAX = 2000  # meetings in one list (a year of a big team is far less)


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


# No `meetings` area: someone may still be in a meeting after it was switched off
@job("meeting_approval", any_time=True, module="attendance")
async def ask_approval(db: AsyncSession, now: datetime | None = None) -> dict:
    """A meeting past approval_after_minutes: its manager (the admins if there is none) is asked, once."""
    now = now or datetime.now(timezone.utc)
    after = timedelta(minutes=cfg().meetings.approval_after_minutes)
    rows = (
        await db.scalars(
            select(Meeting)
            .where(
                Meeting.approval == "",
                Meeting.lock_event_id.is_(None),  # made from an unlock: already approved there
                Meeting.started_at <= now - after,
                Meeting.started_at > now - timedelta(days=7),
                or_(Meeting.ended_at.is_(None), Meeting.ended_at > Meeting.started_at + after),
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    asked = 0
    for m in rows:
        user = await db.get(User, m.user_id)
        if user is None:
            continue
        m.approval, m.approval_asked_at = "pending", now
        mins = int(after.total_seconds() // 60)
        told = await break_service._told_about(db, user)
        if told:
            notification_service.notify(
                db,
                told,
                "attendance.meeting_approval",
                f"{user.name}'s meeting has passed {mins} minutes: approve or reject it",
                f"{KIND_NAMES.get(m.kind, m.kind)}: {m.title[:120]}",
                PAGE,
            )
        notification_service.notify(
            db,
            [user.id],
            "attendance.meeting_approval",
            f"Your meeting has passed {mins} minutes",
            "Your manager was asked to approve it. If it is rejected, only the first "
            f"{mins} minutes count as a meeting.",
            PAGE,
        )
        asked += 1
    await db.commit()
    return {"asked": asked}


# No `meetings` area: the MoM can be written after it was switched off
@job("meeting_mom_reminders", any_time=True, module="attendance")
async def remind_mom(db: AsyncSession, now: datetime | None = None) -> dict:
    """A meeting that ended without its MoM (check-out, auto, unlock): remind the person, once."""
    now = now or datetime.now(timezone.utc)
    rows = (
        await db.scalars(
            select(Meeting)
            .where(
                Meeting.ended_at.is_not(None),
                Meeting.mom.is_(None),
                Meeting.mom_reminded_at.is_(None),
                Meeting.ended_at <= now - timedelta(hours=cfg().meetings.mom_remind_hours),
                Meeting.ended_at > now - timedelta(days=30),
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    for m in rows:
        m.mom_reminded_at = now
        notification_service.notify(
            db,
            [m.user_id],
            "attendance.meeting_mom",
            "Please write the minutes of your meeting",
            m.title[:120],
            PAGE,
        )
    await db.commit()
    return {"reminded": len(rows)}


@job("meetings_from_unlocks", any_time=True, module="monitoring")
async def from_unlocks(db: AsyncSession, now: datetime | None = None) -> dict:
    """A laptop lock whose unlock was approved as a meeting or client visit becomes a meeting that needs its MoM.
    The monitoring server already counts that time as a meeting; nothing is sent back. Safe to run again: one
    meeting per lock (uq_meetings_lock_event)."""
    from app.services import monitoring_service  # it is large and needs the server's address

    now = now or datetime.now(timezone.utc)
    reasons = set(cfg().meetings.unlock_reasons)
    if not reasons or not settings.MONITORING_BASE_URL or not settings.MONITORING_API_KEY:
        return {"made": 0}
    await db.commit()  # no connection held while the monitoring server answers
    data = await monitoring_service.call("GET", "/api/crm/unlock-requests", params={"status": "approved"})
    made = 0
    for r in data.get("requests", []):
        try:
            user_id = int(str(r.get("employee_id")))
            lock_id = int(r["lock_event_id"])
            start_at = _parse(r["closed_at"])
            end_at = _parse(r["reopened_at"])
        except (KeyError, TypeError, ValueError):
            continue
        if r.get("reason_code") not in reasons or not 0 < user_id < 2**31 or end_at <= start_at:
            continue
        if start_at < now - timedelta(days=7):
            continue
        if await db.scalar(select(Meeting.id).where(Meeting.lock_event_id == lock_id)):
            continue
        if await db.get(User, user_id) is None:
            continue
        row = await db.scalar(
            select(Attendance)
            .where(Attendance.user_id == user_id, Attendance.check_in_at <= start_at)
            .order_by(Attendance.check_in_at.desc())
            .limit(1)
        )
        kind = "outside" if r.get("reason_code") == "client_visit" else "office"
        text = str(r.get("reason_text") or "").replace("\x00", "").strip()
        title = (text or ("Client visit" if kind == "outside" else "Meeting") + " (laptop was locked)")[
            : cfg().meetings.title_max
        ]
        m = Meeting(
            user_id=user_id,
            attendance_id=row.id if row is not None else None,
            kind=kind,
            title=title,
            started_at=start_at,
            ended_at=end_at,
            end_source="unlock",
            approval="",
            lock_event_id=lock_id,
        )
        try:
            async with db.begin_nested():
                db.add(m)
        except IntegrityError:  # made by a run a moment earlier
            continue
        audit_service.record(
            db,
            actor=None,
            action="attendance.meeting_from_unlock",
            entity_type="meeting",
            entity_id=m.id,
            after={"lock_event_id": lock_id, "reason": r.get("reason_code")},
        )
        notification_service.notify(
            db,
            [user_id],
            "attendance.meeting_mom",
            "Please write the minutes of your meeting",
            "Your laptop unlock was approved as a meeting. Write what was discussed on the Meetings page.",
            PAGE,
        )
        made += 1
    await db.commit()
    return {"made": made}


def _parse(value) -> datetime:
    at = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    if at.tzinfo is None:
        raise ValueError("naive time")
    return at.astimezone(timezone.utc)


# ---------- Lists ----------
async def _who(db: AsyncSession, viewer: User) -> set[int] | None:
    """Whose meetings this person sees: None = everyone (admins), else themselves and the people who report to them."""
    if viewer.role == "admin":
        return None
    ids = set((await db.scalars(select(User.id).where(User.reporting_to == viewer.id))).all())
    return ids | {viewer.id}


def _out(m: Meeting, names: dict[int, str], now: datetime, viewer: User) -> dict:
    end = counted_end(m, now)
    return {
        "id": m.id,
        "user_id": m.user_id,
        "name": names.get(m.user_id, ""),
        "kind": m.kind,
        "title": m.title,
        "started_at": m.started_at.isoformat(),
        "ended_at": m.ended_at.isoformat() if m.ended_at else None,
        "end_source": m.end_source,
        "minutes": max(int((end - m.started_at).total_seconds() // 60), 0),
        "mom": m.mom,
        "mom_pending": m.ended_at is not None and not m.mom,
        "approval": m.approval,
        "decision_comment": m.decision_comment,
        "from_unlock": m.lock_event_id is not None,
        "mine": m.user_id == viewer.id,
    }


async def listing(db: AsyncSession, viewer: User, start: date, end: date, user_id: int | None = None) -> dict:
    """Meetings that started on [start, end] (local days), newest first; and those waiting for this viewer's
    decision, whenever they started."""
    if end < start or (end - start).days > 92:
        raise AppError(422, "bad_range", "Choose up to 92 days.")
    who = await _who(db, viewer)
    if user_id is not None and who is not None and user_id not in who:
        raise AppError(403, "not_your_team", "You can only see your own meetings and your team's.")
    zone = ZoneInfo(cfg().app.timezone)
    lo = datetime.combine(start, time.min, zone)
    hi = datetime.combine(end + timedelta(days=1), time.min, zone)
    q = select(Meeting).where(Meeting.started_at >= lo, Meeting.started_at < hi)
    if user_id is not None:
        q = q.where(Meeting.user_id == user_id)
    elif who is not None:
        q = q.where(Meeting.user_id.in_(who))
    rows = list((await db.scalars(q.order_by(Meeting.started_at.desc()).limit(LIST_MAX))).all())
    waiting_q = select(Meeting).where(Meeting.approval == "pending", Meeting.user_id != viewer.id)
    if who is not None:
        waiting_q = waiting_q.where(Meeting.user_id.in_(who - {viewer.id}))
    waiting = list((await db.scalars(waiting_q.order_by(Meeting.started_at).limit(LIST_MAX))).all())
    ids = {m.user_id for m in rows + waiting}
    names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(ids or {-1})))).all())
    now = datetime.now(timezone.utc)
    meetings = [_out(m, names, now, viewer) for m in rows]
    return {
        "meetings": meetings,
        "waiting": [_out(m, names, now, viewer) for m in waiting],
        "total_minutes": sum(m["minutes"] for m in meetings),
        "mom_pending": sum(1 for m in meetings if m["mom_pending"]),
        "approval_after_minutes": cfg().meetings.approval_after_minutes,
        "mom_min_chars": cfg().meetings.mom_min_chars,
    }


async def minutes(db: AsyncSession, rows: list[Attendance], now: datetime | None = None) -> dict[int, int]:
    """{attendance id: minutes in meetings that day}, inside the day's check-in and check-out (a rejected meeting
    only up to its approval mark)."""
    now = now or datetime.now(timezone.utc)
    by_id = {r.id: r for r in rows}
    total: dict[int, timedelta] = {}
    ids = list(by_id)
    for i in range(0, len(ids), break_service.IDS_PER_QUERY):
        for m in (
            await db.scalars(
                select(Meeting).where(Meeting.attendance_id.in_(ids[i : i + break_service.IDS_PER_QUERY]))
            )
        ).all():
            row = by_id[m.attendance_id]
            s = max(m.started_at, row.check_in_at or m.started_at)
            e = counted_end(m, now)
            e = min(e, row.check_out_at or e)
            total[row.id] = total.get(row.id, timedelta()) + max(e - s, timedelta())
    return {k: int(v.total_seconds() // 60) for k, v in total.items()}


def can_start(user: User) -> bool:
    return visible(user, "meetings")
