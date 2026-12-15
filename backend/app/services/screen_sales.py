"""The office TV's Sales page: leads this month against the target, the funnel, where leads came from, top countries
and follow-ups. Counts only.

The funnel follows the leads that came in this month: all of them -> contacted (no longer new) -> quote or sample
sent (or won) -> order won. Won this month is the last step. Follow-ups are the call-back dates on batch records
(batches area).
"""

import calendar
from datetime import datetime, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.models.batch import BuyerRecord
from app.models.lead import Lead
from app.services import screen_data, screen_settings_service
from app.services.screen_data import count_per_day, day_start, now_utc, on
from app.services.screen_today import leads_tile

WON = "order_won"
OFFERED = ("quote_sent", "sample_sent", WON)
TOP = 5  # sources and countries shown (the card's size, not a tunable)


async def _month(db: AsyncSession, now: datetime) -> dict:
    """Leads so far this month, as a running total per day, and where today's pace ends the month."""
    today = local_day(now)
    first = today.replace(day=1)
    days_in = calendar.monthrange(today.year, today.month)[1]
    got = dict((await db.execute(count_per_day(Lead.created_at, Lead.created_at >= day_start(first)))).all())
    running, total = [], 0
    for i in range(today.day):
        total += got.get(first + timedelta(days=i), 0)
        running.append(total)
    return {
        "count": total,
        "running": running,  # one per day so far, 1st first
        "days_in_month": days_in,
        "on_pace_for": round(total / today.day * days_in),
    }


async def _funnel(db: AsyncSession, now: datetime) -> list[dict]:
    start = day_start(local_day(now).replace(day=1))
    row = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(Lead.status != "new"),
                func.count().filter(Lead.outcome.in_(OFFERED)),
                func.count().filter(Lead.outcome == WON),
            ).where(Lead.created_at >= start)
        )
    ).one()
    names = ("New leads", "Contacted", "Quote or sample sent", "Order won")
    return [{"name": n, "count": c} for n, c in zip(names, row)]


async def _week_top(db: AsyncSession, now: datetime, column) -> list[dict]:
    since = now - timedelta(days=7)
    rows = await db.execute(
        select(column, func.count())
        .where(Lead.created_at >= since, column != "")
        .group_by(column)
        .order_by(func.count().desc(), column)
        .limit(TOP)
    )
    return [{"name": n, "count": c} for n, c in rows.all()]


async def _waiting(db: AsyncSession, now: datetime) -> dict:
    """New leads nobody has answered yet, and how long the oldest has waited."""
    row = (
        await db.execute(
            select(func.count(), func.min(Lead.created_at)).where(
                Lead.status == "new", Lead.responded_at.is_(None)
            )
        )
    ).one()
    return {"count": row[0], "oldest_minutes": int((now - row[1]).total_seconds() // 60) if row[1] else None}


async def _follow_ups(db: AsyncSession, now: datetime) -> dict | None:
    if not on("batches"):
        return None
    today = local_day(now)
    calls = and_(BuyerRecord.status == "call_back", BuyerRecord.call_back_on.is_not(None))
    row = (
        await db.execute(
            select(
                func.count().filter(and_(calls, BuyerRecord.call_back_on == today)),
                func.count().filter(and_(calls, BuyerRecord.call_back_on < today)),
            )
        )
    ).one()
    return {"due_today": row[0], "missed": row[1]}


async def _counts(db: AsyncSession) -> dict:
    """Everything but the targets (kept cache_seconds)."""
    now = now_utc()
    funnel = await _funnel(db, now)
    return {
        "leads": await leads_tile(db, now),
        "waiting": await _waiting(db, now),
        "month": await _month(db, now),
        "won": {"count": funnel[-1]["count"]},
        "funnel": funnel,
        "sources": await _week_top(db, now, Lead.source),
        "countries": await _week_top(db, now, Lead.country),
        "follow_ups": await _follow_ups(db, now),
    }


async def build(db: AsyncSession) -> dict:
    """The kept counts plus the targets read fresh, so a new target shows at once on every server process (each keeps
    its own copy of the counts). 0 = no target line."""
    out = await screen_data.cached("sales", lambda: _counts(db))
    targets = (await screen_settings_service.get_settings(db))["targets"]
    return out | {
        "month": out["month"] | {"target": targets["leads_month"] or None},
        "won": out["won"] | {"target": targets["orders_month"] or None},
    }
