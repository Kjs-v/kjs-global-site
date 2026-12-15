"""Giving many rows at once to one or more people: one ticket each."""

import zlib
from datetime import datetime, timezone

from sqlalchemy import (
    select,
    text,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import local_day
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import visible
from app.core.permissions import effective_permissions
from app.models.assignment import AssignmentItem
from app.models.batch import Batch, BuyerRecord
from app.models.lead import Lead, LeadNote
from app.models.leave import LeaveRequest
from app.models.user import User
from app.services import audit_service, notification_service, ticket_work_service
from app.services.assign._common import _giveable
from app.services.leads_hub._common import KEYS, MAX_ID, PERSON


# ---------- Giving out ----------
def _parse_keys(keys: list[str]) -> list[tuple[str, int]]:
    out, seen = [], set()
    for k in keys:
        kind, _, n = k.partition(":")
        if kind not in KEYS or not (n.isascii() and n.isdigit()) or not 0 < int(n) <= MAX_ID:
            raise AppError(422, "bad_key", "Some rows were not understood: reload the page.", {"key": k[:40]})
        if (kind, int(n)) not in seen:
            seen.add((kind, int(n)))
            out.append((kind, int(n)))
    return out


def _shares(free: int, people: list[dict]) -> list[int]:
    """How many each person gets: the typed numbers in order (the last ones get fewer if rows run out), else even
    turn by turn (the first people get one more when it doesn't divide)."""
    if all(p.get("count") is None for p in people):
        return [free // len(people) + (1 if i < free % len(people) else 0) for i in range(len(people))]
    out, left = [], free
    for p in people:
        n = min(p.get("count") or 0, left)
        out.append(n)
        left -= n
    return out


async def assign(db: AsyncSession, actor: User, keys: list[str], people: list[dict]) -> dict:
    items = _parse_keys(keys)
    if not items:
        raise AppError(422, "nothing_picked", "Pick the leads to give first.")
    most = cfg().leads.assign_max
    if len(items) > most:
        raise AppError(422, "too_many", f"At most {most} at a time.", {"max": most})
    ids = [p["user_id"] for p in people]
    if not ids or len(set(ids)) != len(ids):
        raise AppError(422, "bad_people", "Pick each person once.")
    if any(p.get("count") is not None and p["count"] < 0 for p in people):
        raise AppError(422, "bad_people", "A number can't be below zero.")
    if any(k == "record" for k, _ in items) and not visible(actor, "batches"):
        raise AppError(403, "forbidden", "Imported records are switched off for you.")
    # Same lock as the auto-assign run: a record is never given by both at once
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": zlib.crc32(b"auto_assign")})
    # The people first (shared lock, id order), then the rows: disabling someone waits for this, or this for it,
    # so nothing lands on a just-disabled account (the same order as leads.work.assign)
    targets = {
        u.id: u
        for u in (
            await db.scalars(
                select(User)
                .where(User.id.in_(ids))
                .order_by(User.id)
                .with_for_update(read=True)
                .execution_options(populate_existing=True)
            )
        ).all()
    }
    today = local_day(datetime.now(timezone.utc))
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
    for uid in ids:
        u = targets.get(uid)
        if u is None or u.status != "active":
            raise AppError(422, "bad_user", "Pick active colleagues only.", {"user_id": uid})
        if "leads.view" not in effective_permissions(u):
            raise AppError(422, "bad_user", f"{u.name} can't work on leads.", {"user_id": uid})
        if uid in away:
            raise AppError(422, "on_leave", f"{u.name} is on leave today.", {"user_id": uid})
        if any(k == "record" for k, _ in items) and not visible(u, "batches"):
            # Records go into their batch: someone who can't open My batches would hold them (and be blocked
            # from new batches) for nothing
            raise AppError(
                422,
                "no_batches",
                f"{u.name} can't open My batches: give them enquiries only.",
                {"user_id": uid},
            )
    # One buyer = one person: an enquiry key (old tabs) stands for its buyer too. A buyer is given whole (every free
    # open enquiry, to one colleague) and only when none of their open enquiries is with someone.
    lead_ids = [n for k, n in items if k == "lead"]
    pid_of = (
        dict((await db.execute(select(Lead.id, PERSON).where(Lead.id.in_(lead_ids)))).all())
        if lead_ids
        else {}
    )
    order: list[int] = []  # buyers in the order picked, once each
    for k, n in items:
        p = pid_of.get(n) if k == "lead" else n if k == "person" else None
        if p is not None and p not in order:
            order.append(p)
    # Lock every enquiry of those buyers (id order: two admins at once never deadlock)
    locked = (
        (
            await db.scalars(
                select(Lead)
                .where(PERSON.in_(order))
                .order_by(Lead.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).all()
        if order
        else []
    )
    by_person: dict[int, list[Lead]] = {}
    for x in locked:
        by_person.setdefault(x.person_id or x.id, []).append(x)
    held_by = {x.assigned_to for x in locked if x.assigned_to is not None}
    active = (
        set(await db.scalars(select(User.id).where(User.id.in_(held_by), User.status == "active")))
        if held_by
        else set()
    )
    people_free: dict[int, list[Lead]] = {}
    for p in order:
        group = by_person.get(p, [])
        if any(x.assigned_to in active and x.status != "closed" for x in group):
            continue  # the buyer is with someone: skipped, never moved
        free_ones = [x for x in group if x.assigned_to is None and x.status != "closed" and x.outcome == ""]
        if free_ones:
            people_free[p] = free_ones
    rec_ids = sorted(n for k, n in items if k == "record")
    recs = (
        {
            x.id: x
            for x in (
                await db.scalars(
                    # Free ones only: a record in someone's batch is never locked here (its batch is locked first by
                    # update_record and take_back: locking it here too could deadlock)
                    select(BuyerRecord)
                    .where(BuyerRecord.id.in_(rec_ids), *_giveable())
                    .order_by(BuyerRecord.id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).all()
        }
        if rec_ids
        else {}
    )
    # Only what the locked queries found free, in the order the admin picked (newest first, oldest first...)
    free: list[tuple[str, object]] = []
    done: set[int] = set()
    for k, n in items:
        if k == "record":
            if (r := recs.get(n)) is not None:
                free.append(("record", r))
            continue
        p = pid_of.get(n) if k == "lead" else n
        if p in people_free and p not in done:
            done.add(p)
            free.append(("person", people_free[p]))
    shares = _shares(len(free), people)
    now = datetime.now(timezone.utc)
    given, pos = [], 0
    for p, share in zip(people, shares):
        mine = free[pos : pos + share]
        pos += share
        if not mine:
            continue
        u = targets[p["user_id"]]
        batch = None
        for kind, x in mine:
            if kind == "person":
                for e in x:
                    e.assigned_to, e.handed_at, e.handed_warned_on = u.id, now, None
                    db.add(
                        LeadNote(
                            lead_id=e.id, user_id=actor.id, kind="handover", text=f"Assigned to {u.name}"
                        )
                    )
            else:
                if batch is None:
                    # Into their open batch (one at a time per person), else a new one for today
                    batch = await db.scalar(
                        select(Batch).where(Batch.user_id == u.id, Batch.status == "open").with_for_update()
                    )
                    if batch is None:
                        batch = Batch(user_id=u.id, day=today, size=0, status="open")
                        db.add(batch)
                        await db.flush()
                x.status, x.batch_id, x.assigned_at = "assigned", batch.id, now
                batch.size += 1
        n_leads = sum(len(x) for k, x in mine if k == "person")  # enquiries (a buyer may have sent several)
        n_recs = sum(1 for k, _ in mine if k == "record")
        what = ", ".join(
            x for x in (f"{n_leads} enquiries" if n_leads else "", f"{n_recs} records" if n_recs else "") if x
        )
        t = await ticket_work_service.work_ticket(
            db,
            actor,
            title=f"{len(mine)} leads from {actor.name}, {today:%d %b}",
            description=(
                f"{what} given to {u.name} from the leads page. Work them on My leads / My batches. This ticket closes"
                " by itself when none of them is still open with you."
            ),
            assignee_ids=[u.id],
            source="assignment",
            page_path="/employee/dashboard",
        )
        if t:
            for kind, x in mine:
                for e in x if kind == "person" else [x]:
                    db.add(
                        AssignmentItem(
                            ticket_id=t["id"],
                            user_id=u.id,
                            lead_id=e.id if kind == "person" else None,
                            record_id=e.id if kind == "record" else None,
                        )
                    )
        notification_service.notify(
            db,
            [u.id],
            "lead.assigned",
            f"{len(mine)} leads given to you",
            f"From {actor.name}: {what}.",
            "/employee/dashboard",
        )
        given.append(
            {"user_id": u.id, "name": u.name, "leads": n_leads, "records": n_recs, "ticket_id": t and t["id"]}
        )
    audit_service.record(
        db,
        actor=actor,
        action="leads.bulk_assigned",
        entity_type="lead",
        after={
            "given": [{k: g[k] for k in ("user_id", "leads", "records", "ticket_id")} for g in given],
            "leads": [e.id for k, x in free[:pos] if k == "person" for e in x],
            "records": [x.id for k, x in free[:pos] if k == "record"],
            "skipped": len(items) - len(free),
        },
    )
    await db.commit()
    return {"given": given, "skipped": len(items) - len(free), "not_given": len(free) - pos}
