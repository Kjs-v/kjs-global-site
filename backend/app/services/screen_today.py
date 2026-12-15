"""The office TV's Today page: people in today, new leads, tickets, website visitors and tasks. Counts only.

People: the same day states as the Employees window (people_service._state): checked in, on leave, not in yet. On a
break = a break started and not ended. Active staff only (status active).
"""

from datetime import datetime, time, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day, tz
from app.core.config.ini import cfg
from app.models.attendance import Attendance
from app.models.breaks import Break
from app.models.lead import Lead
from app.models.shift import Shift
from app.models.site_event import SiteEvent
from app.models.task import Task
from app.models.user import User
from app.services import screen_support, ticket_settings_service
from app.services.calendar_service import holiday_set
from app.services.people_service import _state
from app.services.screen_data import count_per_day, day_start, days_back, now_utc, on, per_day


async def _people(db: AsyncSession, now: datetime) -> dict:
    local = now.astimezone(tz())
    today = local.date()
    users = list(await db.scalars(select(User).where(User.status == "active")))
    rows = {a.user_id: a for a in await db.scalars(select(Attendance).where(Attendance.day == today))}
    starts = {s.id: s.start_time for s in await db.scalars(select(Shift))}
    holiday = today in await holiday_set(db, today.year, today.year)
    default_start = time.fromisoformat(cfg().app.shift_start)
    states = [
        _state(u, rows.get(u.id), today, holiday, local.time(), starts.get(u.shift_id) or default_start)
        for u in users
    ]
    breaks = list(
        await db.scalars(
            select(Break.started_at)
            .join(User, User.id == Break.user_id)
            .where(
                Break.ended_at.is_(None),
                User.status == "active",
                # older than a shift = a forgotten break, not someone on a break now (as break_service.remind)
                Break.started_at > now - timedelta(hours=cfg().attendance.max_shift_hours),
            )
        )
    )
    return {
        "staff": len(users),
        "in": states.count("present"),
        "on_leave": states.count("leave") + states.count("half_day"),
        "not_in_yet": states.count("not_in_yet"),
        "absent": states.count("absent"),
        "on_break": len(breaks) if on("breaks") else None,
        "longest_break_minutes": int((now - min(breaks)).total_seconds() // 60)
        if breaks and on("breaks")
        else None,
        "shift_start": cfg().app.shift_start,
    }


async def leads_tile(db: AsyncSession, now: datetime) -> dict:
    """New leads today, per day for chart_days, this week and last week (weeks start on Monday)."""
    today = local_day(now)
    days = days_back(today, cfg().screen.chart_days)
    monday = today - timedelta(days=today.weekday())
    last_monday = monday - timedelta(days=7)
    first = day_start(min(days[0], last_monday))
    rows = (await db.execute(count_per_day(Lead.created_at, Lead.created_at >= first))).all()
    got = dict(rows)
    week = sum(n for d, n in got.items() if d >= monday)
    # Last week up to the same weekday, so Wednesday is compared with last Monday-Wednesday, not a whole week
    last_week = sum(n for d, n in got.items() if last_monday <= d <= last_monday + (today - monday))
    return {
        "today": got.get(today, 0),
        "yesterday": got.get(today - timedelta(days=1), 0),
        "days": [d.isoformat() for d in days],
        "per_day": per_day(rows, days),
        "this_week": week,
        "last_week_same_days": last_week,
    }


async def _website(db: AsyncSession, now: datetime) -> dict | None:
    if not on("site_insights"):
        return None
    start = day_start(local_day(now))
    visitors = await db.scalar(
        select(func.count(func.distinct(SiteEvent.visit_id))).where(SiteEvent.at >= start)
    )
    return {"visitors_today": visitors or 0}


async def _tasks(db: AsyncSession, now: datetime) -> dict:
    tomorrow = day_start(local_day(now) + timedelta(days=1))
    open_ = and_(Task.status != "done", Task.due_at.is_not(None))
    row = (
        await db.execute(
            select(
                func.count().filter(and_(open_, Task.due_at >= now, Task.due_at < tomorrow)),
                func.count().filter(and_(open_, Task.due_at < now)),
            )
        )
    ).one()
    return {"due_today": row[0], "overdue": row[1]}


async def build(db: AsyncSession) -> dict:
    now = now_utc()
    tickets = None
    if on("tickets"):
        settings = await ticket_settings_service.get_settings(db)
        tickets = await screen_support.tile(db, settings, now, local_day(now))
        tickets["reply_on_time"] = await screen_support.reply_on_time(db, settings, now)
    return {
        "people": await _people(db, now) if on("attendance") else None,
        "leads": await leads_tile(db, now),
        "tickets": tickets,
        "website": await _website(db, now),
        "tasks": await _tasks(db, now),
        "monitoring": None,  # open alerts and laptops reporting: added with the pop-ups (step 4)
    }
