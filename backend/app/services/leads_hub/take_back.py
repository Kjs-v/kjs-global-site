"""Take-back of enquiries given from the leads page (the `leads_take_back` job)."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import (
    func,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config.ini import cfg
from app.jobs.runner import job
from app.models.lead import Lead, LeadNote
from app.models.leave import LeaveRequest
from app.services import audit_service, lead_person_service, notification_service
from app.services.calendar_service import CalendarService, holiday_set
from app.services.leads_hub._common import PERSON
from app.services.leads_hub.closing import close_finished


# ---------- Take-back of enquiries given from here ----------
@job("leads_take_back")
async def leads_take_back(db: AsyncSession) -> dict:
    """Enquiries given from the leads page with no reply in time go back to the list; their tickets close."""
    return await take_back_leads(db, datetime.now(timezone.utc))


async def take_back_leads(db: AsyncSession, now: datetime) -> dict:
    """Enquiries given from the leads page and still "new" after take_back_days working days go back to unassigned
    (visible to everyone with leads.view again); the working day before, one bell a day. The caller commits.
    By buyer (one buyer = one person): a buyer's open enquiries with that colleague go back together, and only when
    every one of them is still "new" (one answered = the colleague is working the buyer: nothing goes back). The
    clock is the latest give. Then buyers split between a colleague and the free list are joined (old data)."""
    today, days = local_day(now), cfg().assign.take_back_days
    holidays = await holiday_set(db, today.year - 1, today.year + 1)
    given = (
        await db.execute(
            select(PERSON, Lead.assigned_to, func.max(Lead.handed_at))
            .where(Lead.handed_at.is_not(None), Lead.status == "new", Lead.assigned_to.is_not(None))
            .group_by(PERSON, Lead.assigned_to)
            .order_by(PERSON)
        )
    ).all()
    back: dict[int, list[int]] = {}
    warn: dict[int, int] = {}
    away_of: dict[int, set] = {}
    for pid, uid, handed in given:
        # Every open enquiry of this buyer with this colleague, locked (being saved right now: checked next run)
        mine_q = (
            select(Lead)
            .where(PERSON == pid, Lead.assigned_to == uid, Lead.status != "closed")
            .order_by(Lead.id)
        )
        group = (await db.scalars(mine_q.with_for_update(skip_locked=True))).all()
        total = await db.scalar(select(func.count()).select_from(mine_q.subquery()))
        if len(group) != total or not group or any(x.status != "new" or x.handed_at is None for x in group):
            # one is being saved, the colleague answered the buyer, or one was never on the clock (their own typed-in
            # lead, a hand-over): nothing goes back
            continue
        if uid not in away_of:
            away_of[uid] = await _away(db, uid, today, holidays)
        due = CalendarService.add_working_days(local_day(handed), days, away_of[uid])
        if today >= due:
            for x in group:
                db.add(
                    LeadNote(
                        lead_id=x.id,
                        user_id=uid,
                        kind="handover",
                        text=f"Taken back: no reply in {days} working days",
                    )
                )
                x.assigned_to, x.handed_at, x.handed_warned_on = None, None, None
                back.setdefault(uid, []).append(x.id)
        elif (
            today not in away_of[uid]
            and CalendarService.add_working_days(today, 1, away_of[uid]) >= due
            and any(x.handed_warned_on != today for x in group)
        ):
            for x in group:
                x.handed_warned_on = today
            warn[uid] = warn.get(uid, 0) + len(group)
    for uid, n in warn.items():
        notification_service.notify(
            db,
            [uid],
            "lead.take_back_soon",
            f"{n} leads will be taken back tomorrow",
            "Reply to each one today, or they go back to the list for others.",
            "/employee/dashboard",
        )
    for uid, ids in back.items():
        notification_service.notify(
            db,
            [uid],
            "lead.taken_back",
            f"{len(ids)} leads taken back",
            f"No reply after {days} working days, so they are open to others again.",
            "/employee/dashboard",
        )
        audit_service.record(
            db,
            actor=None,
            action="leads.taken_back",
            entity_type="lead",
            after={"leads": ids, "user_id": uid, "days": days},
        )
    await db.flush()
    joined = 0
    for pid in await lead_person_service.split_people(db):
        _, moved = await lead_person_service.join_holder(db, pid)
        joined += len(moved)
    closed = await close_finished(db, None)
    return {
        "leads_back": sum(len(v) for v in back.values()),
        "leads_warned": sum(warn.values()),
        "leads_joined": joined,
        "tickets_closed": closed,
    }


async def _away(db: AsyncSession, user_id: int, today: date, holidays: set) -> set:
    away = set(holidays)
    for lv in (
        await db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.user_id == user_id,
                LeaveRequest.status == "approved",
                LeaveRequest.end_date >= today - timedelta(days=60),
            )
        )
    ).all():
        d = lv.start_date
        while d <= lv.end_date:
            away.add(d)
            d += timedelta(days=1)
    return away
