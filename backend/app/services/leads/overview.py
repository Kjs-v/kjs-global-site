"""Lead numbers for the admin overview."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.lead import Lead
from app.services.leads.listing import group_contacts


async def counts(db: AsyncSession) -> dict[str, int]:
    rows = await db.execute(select(Lead.status, func.count()).group_by(Lead.status))
    return {s: n for s, n in rows.all()}


async def people_count(db: AsyncSession) -> int:
    """How many people sent the leads (group_contacts: same phone or email = one person), the number the Leads
    page lists. The 5000 newest leads."""
    # Only the phone and email (all group_contacts reads), not the whole rows with their messages
    q = select(Lead.phone, Lead.email).order_by(Lead.created_at.desc(), Lead.id.desc()).limit(5000)
    return len(group_contacts([SimpleNamespace(phone=p, email=e) for p, e in (await db.execute(q)).all()]))  # type: ignore[misc]


async def weekly_counts(db: AsyncSession, now: datetime | None = None) -> tuple[int, int]:
    """Leads received in the last 7 days, and in the 7 days before that (rolling windows, so no
    week-start or time zone question). Feeds the trend arrow on the admin overview."""
    now = now or datetime.now(timezone.utc)
    week_ago, two_weeks_ago = now - timedelta(days=7), now - timedelta(days=14)

    async def between(start: datetime, end: datetime) -> int:
        q = select(func.count()).select_from(Lead).where(Lead.created_at >= start, Lead.created_at < end)
        return await db.scalar(q) or 0

    return await between(week_ago, now), await between(two_weeks_ago, week_ago)
