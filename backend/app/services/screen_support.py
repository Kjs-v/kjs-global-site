"""The office TV's Support page (and the ticket tile of Today): counts from the tickets, with the same deadlines the
ticket list uses (ticket_service._due: the severity's hours from sla_from or created_at, plus time on hold).

Ticket numbers are shown (KJS-581), never titles: the TV hangs where visitors can read it.
"""

from datetime import date, datetime, timedelta

from sqlalchemy import and_, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config.ini import cfg
from app.models.ticket import Ticket
from app.services import ticket_service, ticket_settings_service
from app.services.screen_data import count_per_day, day_start, days_back, now_utc, on, per_day, percent


def _rules(settings: dict, now: datetime) -> dict:
    """What the counts below need from the ticket settings."""
    done = ticket_service._done_keys(settings)
    live = Ticket.deleted_at.is_(None)
    return {
        "live": live,
        "open": and_(live, Ticket.status.not_in(done)) if done else live,
        "sla": bool(ticket_service._hours(settings, "resolve_hours")),
        "due": ticket_service._due(settings, "resolve_hours", now),
        "reply_by": ticket_service._due(settings, "respond_hours", now),
        "reply_sla": bool(ticket_service._hours(settings, "respond_hours")),
    }


async def tile(db: AsyncSession, settings: dict, now: datetime, today: date) -> dict:
    """Open, late (past the deadline), due later today, closed today and new today."""
    r = _rules(settings, now)
    start, tomorrow = day_start(today), day_start(today + timedelta(days=1))
    late = func.count().filter(and_(r["open"], r["due"] < now)) if r["sla"] else literal(0)
    due_today = (
        func.count().filter(and_(r["open"], r["due"] >= now, r["due"] < tomorrow)) if r["sla"] else literal(0)
    )
    row = (
        await db.execute(
            select(
                func.count().filter(r["open"]),
                late,
                due_today,
                func.count().filter(and_(r["live"], Ticket.done_at >= start)),
                func.count().filter(and_(r["live"], Ticket.created_at >= start)),
            ).select_from(Ticket)
        )
    ).one()
    return {"open": row[0], "late": row[1], "due_today": row[2], "closed_today": row[3], "new_today": row[4]}


async def reply_on_time(db: AsyncSession, settings: dict, now: datetime) -> int | None:
    """Of the tickets raised in the last on_time_days days whose first-reply time is up (or that got a reply), the
    percent answered in time. None when there are none yet."""
    r = _rules(settings, now)
    if not r["reply_sla"]:
        return None
    since = now - timedelta(days=cfg().screen.on_time_days)
    counted = and_(
        r["live"],
        Ticket.created_at >= since,
        r["reply_by"].is_not(None),
        (Ticket.first_response_at.is_not(None)) | (r["reply_by"] < now),
    )
    met = and_(counted, Ticket.first_response_at.is_not(None), Ticket.first_response_at <= r["reply_by"])
    row = (await db.execute(select(func.count().filter(met), func.count().filter(counted)))).one()
    return percent(row[0], row[1])


async def _solved_on_time(db: AsyncSession, settings: dict, now: datetime) -> int | None:
    """Of the tickets finished in the last on_time_days days that had a deadline, the percent finished by it."""
    r = _rules(settings, now)
    if not r["sla"]:
        return None
    since = now - timedelta(days=cfg().screen.on_time_days)
    counted = and_(r["live"], Ticket.done_at >= since, r["due"].is_not(None))
    met = and_(counted, Ticket.done_at <= r["due"])
    row = (await db.execute(select(func.count().filter(met), func.count().filter(counted)))).one()
    return percent(row[0], row[1])


async def build(db: AsyncSession) -> dict:
    if not on("tickets"):
        return {"off": True}
    now = now_utc()
    today = local_day(now)
    settings = await ticket_settings_service.get_settings(db)
    r = _rules(settings, now)
    prefix = settings["prefix"]
    days = days_back(today, cfg().screen.chart_days)
    first = day_start(days[0])
    opened = await db.execute(count_per_day(Ticket.created_at, r["live"], Ticket.created_at >= first))
    closed = await db.execute(count_per_day(Ticket.done_at, r["live"], Ticket.done_at >= first))
    by_severity = dict(
        (
            await db.execute(select(Ticket.severity, func.count()).where(r["open"]).group_by(Ticket.severity))
        ).all()
    )
    soon_end = now + timedelta(hours=cfg().screen.breach_soon_hours)
    soon = {"count": 0, "next": None, "minutes": None}
    if r["sla"]:
        soon_q = select(Ticket.number, r["due"]).where(r["open"], r["due"] >= now, r["due"] < soon_end)
        rows = (await db.execute(soon_q.order_by(r["due"]))).all()
        if rows:
            soon = {
                "count": len(rows),
                "next": f"{prefix}{rows[0][0]}",
                "minutes": max(0, int((rows[0][1] - now).total_seconds() // 60)),
            }
    oldest = (
        await db.execute(
            select(Ticket.number, Ticket.created_at).where(r["open"]).order_by(Ticket.created_at).limit(1)
        )
    ).first()
    return {
        "off": False,
        "tickets": await tile(db, settings, now, today),
        "days": [d.isoformat() for d in days],
        "opened": per_day(opened.all(), days),
        "closed": per_day(closed.all(), days),
        "on_time_days": cfg().screen.on_time_days,
        "reply_on_time": await reply_on_time(db, settings, now),
        "solved_on_time": await _solved_on_time(db, settings, now),
        # Open tickets per severity, in the settings' order (most urgent first), as renamed; p1 = shown in red
        "by_severity": [
            {
                "name": settings["terms"].get(s["key"], s["key"]),
                "count": by_severity.get(s["key"], 0),
                "p1": s["p1"],
            }
            for s in settings["severities"]
        ],
        "soon_hours": cfg().screen.breach_soon_hours,
        "soon": soon,
        "oldest": {"number": f"{prefix}{oldest[0]}", "days": (now - oldest[1]).days} if oldest else None,
    }
