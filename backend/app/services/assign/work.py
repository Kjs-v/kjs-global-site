"""Working a batch: my batches, my call-backs, saving a record's result, giving back an open batch."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.outcomes import KEYS as OUTCOME_KEYS
from app.core.outcomes import WASTE
from app.models.batch import Batch, BuyerRecord
from app.models.user import User
from app.services import audit_service
from app.services.assign._common import WORKED, _batch_over
from app.services.calendar_service import holiday_set


# ---------- Working a batch ----------
def record_out(r: BuyerRecord) -> dict:
    return {
        "id": r.id,
        "category": r.category,
        "company": r.company,
        "contact_name": r.contact_name,
        "email": r.email,
        "phone": r.phone,
        "country": r.country,
        "website": r.website,
        "notes": r.notes,
        "status": r.status,
        "outcome": r.outcome,
        "result": r.result,
        "call_back_on": r.call_back_on,
        "lead_id": r.lead_id,
        "done_at": r.done_at,
    }


async def my_batches(db: AsyncSession, user: User) -> list[dict]:
    batches = (
        await db.scalars(
            select(Batch)
            .where(Batch.user_id == user.id)
            .order_by(Batch.status != "open", Batch.id.desc())
            .limit(10)
        )
    ).all()
    out = []
    for b in batches:
        recs = (
            await db.scalars(select(BuyerRecord).where(BuyerRecord.batch_id == b.id).order_by(BuyerRecord.id))
        ).all()
        done = sum(1 for r in recs if r.status in WORKED) + b.no_replies  # no-reply calls count too
        out.append(
            {
                "id": b.id,
                "day": b.day,
                "status": b.status,
                "size": b.size,
                "done": done,
                "records": [
                    record_out(r) for r in recs
                ],  # a finished batch's too: "Make a lead" stays possible
            }
        )
    return out


async def return_open_batch(db: AsyncSession, user_id: int) -> int:
    """Give back the unfinished buyers of this person's open batch (they left, or were disabled). The
    batch becomes "returned" (not "done": half of it was never worked on). Returns how many came back.
    The caller commits."""
    # The open batch is locked first, then records: the same order as update_record and take_back (no deadlock)
    batch = await db.scalar(
        select(Batch).where(Batch.user_id == user_id, Batch.status == "open").with_for_update()
    )
    # Their call-backs (in any of their batches) go back too: nobody would call them
    mine = select(Batch.id).where(Batch.user_id == user_id).scalar_subquery()
    called = (
        await db.execute(
            update(BuyerRecord)
            .where(BuyerRecord.batch_id.in_(mine), BuyerRecord.status == "call_back")
            .values(
                notes=case(
                    (BuyerRecord.outcome != "", BuyerRecord.notes + "\nEarlier note: " + BuyerRecord.outcome),
                    else_=BuyerRecord.notes,
                ),
                outcome="",
                result="",
                status="new",
                batch_id=None,
                assigned_at=None,
                call_back_on=None,
                call_back_rang_on=None,
                call_back_warned_on=None,
                returned_at=datetime.now(timezone.utc),
                returned_from=user_id,
            )
        )
    ).rowcount
    if batch is None:
        return called
    # A waste result (spam, wrong number...) is finished, never sent to anyone again
    await db.execute(
        update(BuyerRecord)
        .where(
            BuyerRecord.batch_id == batch.id, BuyerRecord.status == "assigned", BuyerRecord.result.in_(WASTE)
        )
        .values(status="skipped", done_at=datetime.now(timezone.utc))
    )
    back = (
        await db.execute(
            update(BuyerRecord)
            .where(BuyerRecord.batch_id == batch.id, BuyerRecord.status == "assigned")
            .values(
                # The last person's call-back and note were theirs: the note is kept in the notes, the next person
                # starts clean (else their take-back would never come)
                notes=case(
                    (BuyerRecord.outcome != "", BuyerRecord.notes + "\nEarlier note: " + BuyerRecord.outcome),
                    else_=BuyerRecord.notes,
                ),
                outcome="",
                result="",
                status="new",
                batch_id=None,
                assigned_at=None,
                returned_at=datetime.now(timezone.utc),
                returned_from=user_id,
            )
        )
    ).rowcount
    batch.status = "returned"
    await _batch_over(db, batch, None, "Its person left or was disabled: the records went back to the pool.")
    return back + called


async def my_call_backs(db: AsyncSession, user: User) -> list[dict]:
    """This person's call-backs, soonest first; due = its day has come."""
    today = local_day(datetime.now(timezone.utc))
    recs = (
        await db.scalars(
            select(BuyerRecord)
            .join(Batch, Batch.id == BuyerRecord.batch_id)
            .where(Batch.user_id == user.id, BuyerRecord.status == "call_back")
            .order_by(BuyerRecord.call_back_on, BuyerRecord.id)
            .limit(500)
        )
    ).all()
    return [{**record_out(r), "due": r.call_back_on <= today} for r in recs]


def _status_for(result: str) -> str:
    """The status a result gives its record: call back waits for its day, waste is skipped, the rest is done."""
    return "call_back" if result == "call_back" else "skipped" if result in WASTE else "done"


async def update_record(
    db: AsyncSession,
    user: User,
    record_id: int,
    status: str,
    outcome: str,
    result: str | None = None,
    call_back_on: date | None = None,
) -> dict:
    if result is not None and result != "" and result not in OUTCOME_KEYS:
        raise AppError(422, "bad_result", "Pick a result from the list.", {"value": result})
    r = await db.get(BuyerRecord, record_id)
    # Lock the batch: two quick "done" clicks on its last two records must not both see "1 left"
    batch = await db.get(Batch, r.batch_id, with_for_update=True) if r and r.batch_id else None
    if r is None or batch is None or batch.user_id != user.id:
        raise AppError(404, "not_found", "Record not found.")
    # Read it again under the batch lock: a take-back may have just moved it to the pool (or to someone else)
    r = await db.scalar(
        select(BuyerRecord)
        .where(BuyerRecord.id == record_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if r.batch_id != batch.id:
        raise AppError(
            409, "taken_back", "This record was taken back (no outcome in time) and is no longer yours."
        )
    if r.lead_id:
        # Made a lead: only its note can change. No undo, no new result or day (it would go back to the pool or the
        # call-back flow); the status the form sends is ignored, so a note-only save never touches the result.
        if result not in (None, r.result) or (result is None and status != r.status):
            raise AppError(
                409,
                "already_lead",
                "This record is a lead now: work it from the lead.",
                {"lead_id": r.lead_id},
            )
        before = r.outcome
        r.outcome = outcome.strip()
        audit_service.record(
            db,
            actor=user,
            action="buyer_record.updated",
            entity_type="buyer_record",
            entity_id=r.id,
            before={"outcome": before},
            after={"outcome": r.outcome},
        )
        await db.commit()
        return {"record": record_out(r), "batch_status": batch.status, "left": None}
    if result == "call_back" and not (r.status == "call_back" and call_back_on == r.call_back_on):
        # A new day (the one already set may be today: a note-only save keeps it)
        today, most = local_day(datetime.now(timezone.utc)), cfg().assign.call_back_max_days
        if call_back_on is None or not today < call_back_on <= today + timedelta(days=most):
            raise AppError(
                422,
                "call_back_date",
                f"Pick the day to call back: from tomorrow up to {most} days ahead.",
                {"max_days": most},
            )
        # Its bell rings only on a working day (the auto-assign run skips Sundays and holidays)
        if call_back_on.weekday() == 6 or call_back_on in await holiday_set(
            db, call_back_on.year, call_back_on.year
        ):
            raise AppError(422, "call_back_holiday", "That day is a Sunday or a holiday: pick a working day.")
    was_open = batch.status == "open"
    if not was_open and (r.status != "call_back" or (status == "assigned" and not result)):
        # A finished batch stays finished; reopening it would also block this person from new batches. Only a
        # call-back in it can still be worked (any result, or a new day), never put back to "to do".
        raise AppError(409, "batch_closed", "This batch is already finished.")
    if (
        r.result == "no_reply"
        and r.no_reply_count >= cfg().assign.no_reply_tries
        and (status != "done" or (result is not None and result != "no_reply"))
    ):
        # Closed after its last no-reply try: only its note can change (not its status, not its result)
        raise AppError(
            409, "no_reply_closed", "Nobody answered on any of its tries: it stays closed as no reply."
        )
    day = lambda d: d.isoformat() if d else None  # noqa: E731 (the audit row is JSON)
    before = {
        "status": r.status,
        "outcome": r.outcome,
        "result": r.result,
        "call_back_on": day(r.call_back_on),
    }
    if result:
        # The status follows the result, so the two never disagree and the record never keeps the batch open:
        # call back = waits for its day, waste (spam, wrong number...) = skipped, the rest = done.
        status = _status_for(result)
    elif result is None and r.result and status != _status_for(r.result):
        result = ""  # the status changed away from what its result says (reopened...): the old result goes
    if status == "assigned" and r.status != "assigned":
        r.assigned_at = datetime.now(
            timezone.utc
        )  # back to "to do" (undo): a fresh take-back clock, never an old one
    r.status, r.outcome = status, outcome.strip()
    if result is not None:
        r.result = result
    if status == "call_back":
        if (
            result == "call_back" and call_back_on != r.call_back_on
        ):  # a new day: its bell rings again that day
            r.call_back_on, r.call_back_rang_on, r.call_back_warned_on = call_back_on, None, None
        # A note alone never restarts the take-back clock (else a record could be kept for good): to keep working
        # it, pick a new call-back day (at most call_back_max_days ahead each time)
    else:
        if before["status"] == "call_back" and status == "assigned":
            r.assigned_at = datetime.now(
                timezone.utc
            )  # back to "to do": a fresh take-back clock, never an old one
        r.call_back_on = r.call_back_rang_on = r.call_back_warned_on = None
    r.done_at = datetime.now(timezone.utc) if status in ("done", "skipped") else None
    if result == "no_reply" and r.no_reply_count + 1 < cfg().assign.no_reply_tries:
        # Nobody answered: another person tries later. It goes back to the pool (behind fresh records, not to this
        # person); the try is counted and kept in its notes. The last allowed try closes it as no reply (done).
        r.no_reply_count += 1
        now = datetime.now(timezone.utc)
        r.notes = (
            (r.notes + "\n" if r.notes else "")
            + f"Earlier: no reply ({local_day(now):%d %b})"
            + (f" - {r.outcome}" if r.outcome else "")
        )
        r.status, r.batch_id, r.assigned_at, r.result, r.outcome, r.done_at = "new", None, None, "", "", None
        r.returned_at, r.returned_from = now, batch.user_id
        batch.no_replies += 1  # it left the batch, but the call was made: it counts as worked here
    elif result == "no_reply" and before["result"] != "no_reply":
        r.no_reply_count += 1  # the last allowed try: closed as no reply (done), never given out again
    await db.flush()
    left = await db.scalar(
        select(func.count())
        .select_from(BuyerRecord)
        .where(BuyerRecord.batch_id == batch.id, BuyerRecord.status == "assigned")
    )
    if not was_open:
        pass  # a call-back of a finished batch: the batch stays as it is
    elif left:
        batch.status = "open"
    else:
        # Nothing left to work: "done" if any of it was worked (call-backs too), or emptied by "no reply" calls
        # (the calls were made, so it counts for the day); "returned" only if nothing was done at all
        worked = await db.scalar(
            select(func.count())
            .select_from(BuyerRecord)
            .where(BuyerRecord.batch_id == batch.id, BuyerRecord.status.in_(WORKED))
        )
        batch.status = "done" if worked or batch.no_replies else "returned"
        await _batch_over(db, batch, user, "Every record has a result.")
    from app.services import leads_hub_service  # here: it imports this module

    await leads_hub_service.close_finished(db, user, await leads_hub_service.tickets_of(db, record_id=r.id))
    audit_service.record(
        db,
        actor=user,
        action="buyer_record.updated",
        entity_type="buyer_record",
        entity_id=r.id,
        before=before,
        after={
            "status": r.status,
            "outcome": r.outcome,
            "result": result or r.result,
            "no_replies": r.no_reply_count,
            "call_back_on": day(r.call_back_on),
        },
    )
    await db.commit()
    return {"record": record_out(r), "batch_status": batch.status, "left": left}
