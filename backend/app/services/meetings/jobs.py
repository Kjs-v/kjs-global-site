"""Meeting jobs: ask for approval past the mark, remind about missing minutes, and make meetings from laptop
unlocks approved as a meeting or client visit. Split from meeting_service.py (file size), which imports this."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.config.ini import cfg
from app.jobs.runner import job
from app.models.attendance import Attendance
from app.models.meetings import Meeting
from app.models.user import User
from app.services import audit_service, break_service, notification_service
from app.services.meeting_service import KIND_NAMES, PAGE

LOOK_BACK_DAYS = 7  # unlocks of the last week become meetings (job hours are on working days only)


# Area `meetings`: while it is off nobody can approve or reject (the page is hidden), so nobody is asked
@job("meeting_approval", any_time=True, module="meetings")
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


# Area `meetings`: the reminder links to the Meetings page, which is hidden while it is off
@job("meeting_mom_reminders", any_time=True, module="meetings")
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


@job("meetings_from_unlocks", module="monitoring")  # in job hours: unlocks are approved by day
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
    since = (now - timedelta(days=LOOK_BACK_DAYS)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )  # decided since (older servers ignore it)
    data = await monitoring_service.call(
        "GET", "/api/crm/unlock-requests", params={"status": "approved", "since": since}
    )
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
        if start_at < now - timedelta(days=LOOK_BACK_DAYS):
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
