"""Handing out batches: who may get one, the preview, the run, and the `auto_assign` job."""

import zlib
from datetime import datetime, timezone

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import modules
from app.core.clock import local_day, to_utc, tz
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.jobs.runner import job
from app.models.attendance import Attendance
from app.models.batch import Batch, BuyerRecord
from app.models.catalog import Category
from app.models.leave import LeaveRequest
from app.models.user import User
from app.services import audit_service, notification_service, ticket_work_service
from app.services.assign._common import _giveable
from app.services.assign.reclaim import take_back


# ---------- Who can get a batch ----------
async def _eligible(db: AsyncSession, now: datetime) -> list[tuple[User, int]]:
    """(user, batches already given today) for everyone who may get a batch right now."""
    today = local_day(now)
    checked_in = select(Attendance.user_id).where(
        Attendance.day == today, Attendance.check_in_at.is_not(None), Attendance.check_out_at.is_(None)
    )
    has_open = select(Batch.user_id).where(Batch.status == "open")
    # Leave approved for today (also half a day, or approved after they checked in): no batch
    on_leave = select(LeaveRequest.user_id).where(
        LeaveRequest.status == "approved", LeaveRequest.start_date <= today, LeaveRequest.end_date >= today
    )
    users = (
        await db.scalars(
            select(User)
            .where(
                User.status == "active",
                User.is_available.is_(True),
                User.id.in_(checked_in),
                User.id.not_in(has_open),
                User.id.not_in(on_leave),
            )
            .order_by(User.id)
        )
    ).all()
    counts = dict(
        (
            await db.execute(
                select(Batch.user_id, func.count())
                .where(Batch.day == today, Batch.status != "returned")  # given back: not a batch worked today
                .group_by(Batch.user_id)
            )
        ).all()
    )
    limit = cfg().assign.max_batches_per_day
    # batches = admin (testing): only admins get batches; an employee couldn't open one, and their open batch
    # would then block new ones (R55)
    out = [
        (u, counts.get(u.id, 0))
        for u in users
        if u.categories and counts.get(u.id, 0) < limit and modules.visible(u, "batches")
    ]
    return sorted(out, key=lambda x: (x[1], x[0].id))  # fewest batches today first


async def _run_list(
    db: AsyncSession, now: datetime, one_run: list[dict] | None
) -> list[tuple[User, int, list[str], int]]:
    """(user, batches today, categories, how many) for a run. one_run=None: the saved list (_eligible, everyone's own
    categories, batch_size). one_run: the admin's changes for THIS run only (plan E): people ticked or added, their
    categories and numbers; nothing is saved. Someone added still must be active, not on leave today, without an open
    batch, under max_batches_per_day and able to open My batches (else left out); checked in / receiving tasks are
    the admin's call for someone ADDED (added=True) only: people from the saved list still need both, as they may
    have checked out since the preview."""
    if one_run is None:
        size = cfg().assign.batch_size
        return [(u, n, list(u.categories), size) for u, n in await _eligible(db, now)]
    today = local_day(now)
    ids = [x["user_id"] for x in one_run]
    if len(set(ids)) != len(ids):
        raise AppError(422, "bad_people", "Each person once.")
    known = {c for c in await db.scalars(select(Category.slug))}
    users = {u.id: u for u in (await db.scalars(select(User).where(User.id.in_(ids)))).all()}
    has_open = set(
        await db.scalars(select(Batch.user_id).where(Batch.status == "open", Batch.user_id.in_(ids)))
    )
    away = set(
        await db.scalars(
            select(LeaveRequest.user_id).where(
                LeaveRequest.user_id.in_(ids),
                LeaveRequest.status == "approved",
                LeaveRequest.start_date <= today,
                LeaveRequest.end_date >= today,
            )
        )
    )
    counts = dict(
        (
            await db.execute(
                select(Batch.user_id, func.count())
                .where(Batch.day == today, Batch.status != "returned", Batch.user_id.in_(ids))
                .group_by(Batch.user_id)
            )
        ).all()
    )
    at_work = set(
        await db.scalars(
            select(Attendance.user_id).where(
                Attendance.user_id.in_(ids),
                Attendance.day == today,
                Attendance.check_in_at.is_not(None),
                Attendance.check_out_at.is_(None),
            )
        )
    )
    limit, out = cfg().assign.max_batches_per_day, []
    for x in one_run:
        u = users.get(x["user_id"])
        # Someone switched off, or categories deleted, since the preview: left out (the others still run)
        cats = [c for c in dict.fromkeys(x["categories"]) if c in known]
        if u is None or u.status != "active" or not cats:
            continue
        if (
            not modules.visible(u, "batches")  # couldn't open it
            or u.id in away
            or u.id in has_open
            or counts.get(u.id, 0) >= limit
            or (
                not x.get("added") and not (u.is_available and u.id in at_work)
            )  # from the list: still at work?
        ):
            continue  # can't get a batch right now: left out, like the saved list does
        out.append((u, counts.get(u.id, 0), cats, x["size"]))
    return sorted(out, key=lambda e: (e[1], e[0].id))


async def preview(
    db: AsyncSession, now: datetime | None = None, one_run: list[dict] | None = None
) -> list[dict]:
    """Who would get how many records if we ran now (nothing is saved)."""
    now = now or datetime.now(timezone.utc)
    free = dict(
        (
            await db.execute(
                select(BuyerRecord.category, func.count()).where(*_giveable()).group_by(BuyerRecord.category)
            )
        ).all()
    )
    plan = []
    for user, done_today, cats, size in await _run_list(db, now, one_run):
        take = 0
        for cat in cats:
            n = min(size - take, free.get(cat, 0))
            free[cat] = free.get(cat, 0) - n
            take += n
        plan.append(
            {
                "user_id": user.id,
                "name": user.name,
                "categories": cats,
                "size": size,
                "batches_today": done_today,
                "would_get": take,
            }
        )
    return plan


async def run(
    db: AsyncSession,
    actor: User | None = None,
    now: datetime | None = None,
    one_run: list[dict] | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    # Same lock as the auto_assign job: "Run now" waits for a running job (and a double click
    # waits for the first click), so nobody gets two open batches.
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(b"auto_assign")})
    taken = await take_back(db, now)
    # Tries used up (e.g. assign.ini no_reply_tries was lowered): close them as no reply, never left out of sight
    await db.execute(
        update(BuyerRecord)
        .where(BuyerRecord.status == "new", BuyerRecord.no_reply_count >= cfg().assign.no_reply_tries)
        .values(status="done", result="no_reply", done_at=now)
    )
    given = []
    people = await _run_list(db, now, one_run)
    day_start = to_utc(local_day(now), "00:00")
    for user, _, cats, size in people:
        # A taken-back record goes back to the person it came from only as a last resort: nobody else in this run
        # works its category, and it came back before today (not the same moment it was taken from them).
        others = {c for u, _, cs, _ in people if u.id != user.id for c in cs}
        solo = [c for c in cats if c not in others]
        records = (
            await db.scalars(
                select(BuyerRecord)
                .where(
                    *_giveable(),
                    BuyerRecord.category.in_(cats),
                    or_(
                        BuyerRecord.returned_from.is_(None),
                        BuyerRecord.returned_from != user.id,
                        and_(BuyerRecord.category.in_(solo), BuyerRecord.returned_at < day_start),
                    ),
                )
                # Fresh first, then taken-back ones (the person's own last)
                .order_by(
                    func.coalesce(BuyerRecord.returned_from == user.id, False),
                    BuyerRecord.returned_at.asc().nulls_first(),
                    BuyerRecord.id,
                )
                .limit(size)
                .with_for_update(skip_locked=True)
            )
        ).all()
        if not records:
            continue
        batch = Batch(user_id=user.id, day=local_day(now), size=len(records), status="open")
        db.add(batch)
        await db.flush()
        for r in records:
            r.status, r.batch_id, r.assigned_at = "assigned", batch.id, now
        # Every assignment is a ticket (plan D): no customer details in it, everyone can read tickets
        t = await ticket_work_service.work_ticket(
            db,
            actor,  # None = the auto_assign job (the system)
            title=f"Batch of {len(records)} records, {local_day(now):%d %b}",
            description=(
                f"{len(records)} buyer records ({', '.join(sorted({r.category for r in records}))}) given to "
                f"{user.name}. Work them on My batches. This ticket closes by itself when every record has a result."
            ),
            assignee_ids=[user.id],
            source="batch",
            page_path="/employee/batches",
        )
        batch.ticket_id = t["id"] if t else None  # None: the super admin's ticket lists are empty
        notification_service.notify(
            db,
            [user.id],
            "batch.assigned",
            f"New batch: {len(records)} records",
            "Work through them and mark each one done.",
            "/employee/batches",
        )
        await notification_service.copy_to_admins(
            db,
            "batch.assigned",
            f"{user.name} got a batch of {len(records)} records",
            "",
            "/admin/auto-assign",
            actor=actor.id if actor else None,
            told=[user.id],
        )
        given.append({"user_id": user.id, "name": user.name, "records": len(records)})
    if given:
        audit_service.record(
            db,
            actor=actor,
            action="batches.assigned",
            entity_type="batch",
            # one_run: the changes made for this run only (the saved list stayed as it was)
            after={"given": given, "by": "run_now" if actor else "job"}
            | ({"one_run": one_run} if one_run is not None else {}),
        )
    await db.commit()
    return {"batches": len(given), "given": given, **taken}


def in_assign_hours(now: datetime) -> bool:
    c = cfg().assign
    local = now.astimezone(tz())
    return local.weekday() != 6 and c.work_start <= local.strftime("%H:%M") < c.work_end


@job("auto_assign", module="batches")
async def auto_assign(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    if not in_assign_hours(now):
        return {"skipped": "outside assign hours"}
    return await run(db, None, now)
