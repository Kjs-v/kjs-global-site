"""Take-back: records with no outcome after take_back_days working days go back to the pool; call-backs due."""

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config.ini import cfg
from app.models.batch import Batch, BuyerRecord
from app.models.leave import LeaveRequest
from app.services import audit_service, notification_service
from app.services.assign._common import WORKED, _batch_over
from app.services.calendar_service import CalendarService, holiday_set


async def _away_days(db: AsyncSession, user_id: int, since: date, holidays: set) -> set:
    """Holidays plus this person's approved leave from `since` on: days a take-back clock does not count."""
    away = set(holidays)
    for lv in (
        await db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.user_id == user_id,
                LeaveRequest.status == "approved",
                LeaveRequest.end_date >= since,
            )
        )
    ).all():
        d = lv.start_date
        while d <= lv.end_date:
            away.add(d)
            d += timedelta(days=1)
    return away


async def _call_backs(db: AsyncSession, now: datetime, holidays: set) -> dict:
    """Call-backs due today: one bell per person (once per record, never on their leave or a holiday: it waits for
    their next working day). take_back_days working days after that bell (or after the last note written since), one
    still not finished goes back to the pool, its note kept in the notes; the working day before, a warning bell.
    Records are locked one by one (SKIP LOCKED: one being saved right now is checked next run). The caller commits."""
    today, days = local_day(now), cfg().assign.take_back_days
    rows = (
        await db.execute(
            select(BuyerRecord, Batch.user_id)
            .join(Batch, Batch.id == BuyerRecord.batch_id)
            .where(BuyerRecord.status == "call_back", BuyerRecord.call_back_on <= today)
            .order_by(BuyerRecord.id)
            .with_for_update(of=BuyerRecord, skip_locked=True)
        )
    ).all()
    ring: dict[int, int] = {}
    warn: dict[int, int] = {}
    back: dict[int, list[int]] = {}
    away_of: dict[int, set] = {}
    for r, user_id in rows:
        if user_id not in away_of:
            away_of[user_id] = await _away_days(db, user_id, today - timedelta(days=400), holidays)
        away = away_of[user_id]
        # Counted from the bell (or the last note after it), never before it rang (the job may not have run that day)
        due = (
            CalendarService.add_working_days(r.call_back_rang_on, days, away) if r.call_back_rang_on else None
        )
        if due and today >= due:
            r.notes = (
                (r.notes + "\n" if r.notes else "")
                + f"Earlier: call back {r.call_back_on:%d %b}, not done"
                + (f" - {r.outcome}" if r.outcome else "")
            )
            r.status, r.batch_id, r.assigned_at, r.result, r.outcome = "new", None, None, "", ""
            r.call_back_on = r.call_back_rang_on = r.call_back_warned_on = None
            r.returned_at, r.returned_from = now, user_id
            back.setdefault(user_id, []).append(r.id)
        elif today in away:
            continue  # on leave or a holiday: the bell waits for their next working day
        elif r.call_back_rang_on is None:
            r.call_back_rang_on = today
            ring[user_id] = ring.get(user_id, 0) + 1
        elif CalendarService.add_working_days(today, 1, away) >= due and r.call_back_warned_on != today:
            r.call_back_warned_on = today  # like other records: a bell the working day before
            warn[user_id] = warn.get(user_id, 0) + 1
    for user_id, n in ring.items():
        notification_service.notify(
            db,
            [user_id],
            "record.call_back_due",
            f"{n} call back{'s' if n > 1 else ''} due today",
            "You asked to call these back today.",
            "/employee/batches",
        )
    for user_id, n in warn.items():
        notification_service.notify(
            db,
            [user_id],
            "batch.take_back_soon",
            f"{n} call back{'s' if n > 1 else ''} will be taken back tomorrow",
            "Add an outcome to each one today, or they go to someone else.",
            "/employee/batches",
        )
    for user_id, ids in back.items():
        notification_service.notify(
            db,
            [user_id],
            "batch.taken_back",
            f"{len(ids)} call backs taken back",
            f"No outcome {days} working days after the call-back date, so they go to someone else.",
            "/employee/batches",
        )
        audit_service.record(
            db,
            actor=None,
            action="call_back.taken_back",
            entity_type="buyer_record",
            after={"records": ids, "user_id": user_id, "days": days},
        )
    return {
        "call_backs_due": sum(ring.values()),
        "call_backs_warned": sum(warn.values()),
        "call_backs_back": sum(len(v) for v in back.values()),
    }


async def take_back(db: AsyncSession, now: datetime) -> dict:
    """Records with no outcome after take_back_days working days go back to the pool (for someone else); the
    working day before, their person gets one bell a day. Runs inside run() (same advisory lock as auto-assign).
    Each batch is locked first, like update_record does: a "done" click and a take-back can't cross. The caller
    commits."""
    today = local_day(now)
    days = cfg().assign.take_back_days
    holidays = await holiday_set(db, today.year - 1, today.year + 1)
    batch_ids = (await db.scalars(select(Batch.id).where(Batch.status == "open"))).all()
    back = warned = 0
    for batch_id in batch_ids:
        batch = await db.scalar(
            select(Batch)
            .where(Batch.id == batch_id, Batch.status == "open")
            .with_for_update(skip_locked=True)  # being worked right now: checked again next run
            .execution_options(populate_existing=True)
        )
        if batch is None:
            continue
        recs = (
            await db.scalars(
                select(BuyerRecord).where(BuyerRecord.batch_id == batch.id, BuyerRecord.status == "assigned")
            )
        ).all()
        # Every record still "assigned" can come back, also one with only a note ("call back Friday"): else a batch
        # whose last records have notes never ends and its person never gets a new one. A note restarts the clock
        # (the record's last save), and the note goes with it into the notes for the next person.
        open_recs = list(recs)
        # The person's approved leave doesn't count: the clock stops while they are away
        away = await _away_days(db, batch.user_id, batch.day, holidays)
        tomorrow = CalendarService.add_working_days(today, 1, away)  # their next working day
        due_now, due_tomorrow = [], 0
        for r in open_recs:
            given = local_day(r.assigned_at or batch.created_at)
            if (r.outcome or "").strip() and r.updated_at:
                given = max(given, local_day(r.updated_at))  # noted: counted from the last save
            due = CalendarService.add_working_days(given, days, away)
            if today >= due:
                due_now.append(r)
            elif tomorrow >= due:
                due_tomorrow += 1
        for r in due_now:
            if (r.outcome or "").strip():  # kept for the next person, never lost; they start clean
                r.notes = (r.notes + "\n" if r.notes else "") + f"Earlier note: {r.outcome.strip()}"
                r.outcome = ""
            r.status, r.batch_id, r.assigned_at = "new", None, None
            r.returned_at, r.returned_from = now, batch.user_id
        if due_now:
            back += len(due_now)
            if len(due_now) == len(recs):
                # Nothing left to work: the person can get a new batch. "done" if they finished some of it,
                # "returned" if none of it was worked (so the history reads right)
                worked = await db.scalar(
                    select(func.count())
                    .select_from(BuyerRecord)
                    .where(BuyerRecord.batch_id == batch.id, BuyerRecord.status.in_(WORKED))
                )
                batch.status = "done" if worked or batch.no_replies else "returned"
                await _batch_over(
                    db, batch, None, f"Records with no outcome after {days} working days were taken back."
                )
            notification_service.notify(
                db,
                [batch.user_id],
                "batch.taken_back",
                f"{len(due_now)} records taken back",
                f"They had no outcome after {days} working days, so they go to someone else.",
                "/employee/batches",
            )
            audit_service.record(
                db,
                actor=None,
                action="batch.taken_back",
                entity_type="batch",
                entity_id=batch.id,
                after={"records": [r.id for r in due_now], "user_id": batch.user_id, "days": days},
            )
        if due_tomorrow and batch.warned_on != today and today not in away:  # not while on leave
            batch.warned_on = today
            warned += 1
            notification_service.notify(
                db,
                [batch.user_id],
                "batch.take_back_soon",
                f"{due_tomorrow} records will be taken back tomorrow",
                "Add an outcome to each one today, or they go to someone else.",
                "/employee/batches",
            )
    return {"taken_back": back, "warned": warned, **await _call_backs(db, now, holidays)}
