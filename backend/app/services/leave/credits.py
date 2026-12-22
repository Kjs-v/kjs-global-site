"""The leave run: gives the days that are due, closes ended cycles (carry on, end, encash), and says when days are
about to end. Once a day for everyone; people it failed for are tried again on the next tick.

Safe to run twice and after days of being off: it goes on from the last day already paid for, never before the go-live
date, and every row has its own key. One short transaction per person: one failure stops nobody else. A policy that
changes in the middle of a period starts with the next one: days already given never change."""

import logging
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.core.modules import visible
from app.jobs.runner import job
from app.models.leave_ledger import LeaveBalanceLock, LeaveLedger, LeavePolicy, LeaveSettings, LeaveType
from app.models.user import User
from app.services import notification_service
from app.services.leave import ledger
from app.services.leave.policies import go_live, is_live
from app.services.leave.schedule import DAY, add_months, after_months, cycle_of, period_at, share
from app.services.reminder_service import sent_once

log = logging.getLogger(__name__)
ZERO = Decimal(0)


def _policy_on(policies: list[LeavePolicy], day: date) -> LeavePolicy | None:
    """policies: newest first."""
    return next((p for p in policies if p.effective_from <= day), None)


def _first_policy_after(policies: list[LeavePolicy], day: date) -> date | None:
    return min((p.effective_from for p in policies if p.effective_from > day), default=None)


# ---------- One person, one type (the caller holds the lock) ----------
async def _give_due(
    db: AsyncSession, user: User, kind: LeaveType, policies: list[LeavePolicy], start: date, today: date
) -> list[dict]:
    joined = user.joined_on or start
    works_from = after_months(joined, kind.min_service_months) if kind.min_service_months else joined
    paid = await db.scalar(
        select(func.max(LeaveLedger.period_end)).where(
            LeaveLedger.user_id == user.id, LeaveLedger.leave_type_id == kind.id
        )
    )
    back = await db.scalar(
        select(LeaveBalanceLock.credit_from).where(
            LeaveBalanceLock.user_id == user.id, LeaveBalanceLock.leave_type_id == kind.id
        )
    )
    day = max(d for d in (start, back, paid + DAY if paid else None) if d)
    given = []
    while day <= today:
        p = _policy_on(policies, day)
        if p is None:
            day = _first_policy_after(policies, day)
            if day is None:
                break
            continue
        period = period_at(p, day)
        due = max(day, works_from) if p.timing == "upfront" else period.end
        if works_from > period.end:  # not here yet, or not long enough
            day = period.end + DAY
            continue
        if due > today:
            break
        first = max(day, works_from) if p.prorate else day
        days = share(period, first)
        if days > 0:
            ends = None if p.unused == "carry" else period.cycle_end
            new = await ledger.give(
                db,
                user_id=user.id,
                type_id=kind.id,
                kind="auto_credit",
                days=days,
                effective_on=due,
                expires_on=ends,
                period_end=period.end,
                key=f"credit:{user.id}:{kind.id}:{period.end}",
            )
            if new:
                given.append({"days": float(days), "on": due, "ends": ends, "until": period.end})
        day = period.end + DAY
    return given


async def _close_cycles(
    db: AsyncSession, user: User, kind: LeaveType, policies: list[LeavePolicy], start: date, today: date
) -> None:
    """Days carried into the next cycle: up to the limit, and with their own last day if HR set one. Once per cycle."""
    mine = (LeaveBalanceLock.user_id == user.id, LeaveBalanceLock.leave_type_id == kind.id)
    done = await db.scalar(select(LeaveBalanceLock.closed_until).where(*mine))
    day = max(start, done + DAY) if done else start
    while True:
        p = _policy_on(policies, day)
        if p is None:
            day = _first_policy_after(policies, day)
            if day is None or day > today:
                return
            continue
        end = cycle_of(p, day)[1]
        if end >= today:
            return
        p = _policy_on(policies, end)
        day = end + DAY
        await db.execute(update(LeaveBalanceLock).where(*mine).values(closed_until=end))
        if p.unused != "carry":
            continue
        rows = await ledger.rows_of(db, user.id, kind.id)
        lots = [x for x in ledger.work_out(rows, end)[0] if x.expires_on is None]
        total = sum((x.left for x in lots), ZERO)
        over = max(total - p.carry_limit, ZERO) if p.carry_limit is not None else ZERO
        carried = ZERO
        for lot in lots:
            row = {"user_id": user.id, "type_id": kind.id, "credit_id": lot.id, "effective_on": end}
            drop = min(over, lot.left)
            over -= drop
            if drop:
                await ledger.post(db, **row, kind="expiry", days=-drop, key=f"over:{lot.id}:{end}")
            keep = lot.left - drop
            if keep and p.carry_expires_months:
                await ledger.post(db, **row, kind="carry_forward", days=-keep, key=f"carry:{lot.id}:{end}")
                carried += keep
        if carried:
            await ledger.post(
                db,
                user_id=user.id,
                type_id=kind.id,
                kind="carry_forward",
                days=carried,
                effective_on=day,
                expires_on=add_months(day, p.carry_expires_months) - DAY,
                key=f"carry:{user.id}:{kind.id}:{end}",
            )


async def _end_days(
    db: AsyncSession, user: User, kind: LeaveType, policies: list[LeavePolicy], today: date
) -> None:
    """Credits past their last day: what is left ends, or is encashed (a run's days, where the policy says so). They
    can't be used from that day on whether or not this has run: this is the record of it."""
    rows = await ledger.rows_of(db, user.id, kind.id)
    ended = [
        r
        for r in rows
        if r.credit_id is None and r.kind in ledger.CREDITS and r.expires_on and r.expires_on < today
    ]
    for r in ended:
        left = r.days + sum((x.days for x in rows if x.credit_id == r.id), ZERO)
        if left <= 0:
            continue
        p = _policy_on(policies, r.expires_on)
        encash = r.kind == "auto_credit" and p is not None and p.unused == "encash"
        before = sum(1 for x in rows if x.credit_id == r.id and x.kind in ("expiry", "encashment"))
        await ledger.post(
            db,
            user_id=user.id,
            type_id=kind.id,
            kind="encashment" if encash else "expiry",
            days=-left,
            effective_on=r.expires_on,
            credit_id=r.id,
            key=f"end:{r.id}:{before}",  # leave cancelled later may bring some back: they end again
        )


async def _warn(db: AsyncSession, user: User, kind: LeaveType, today: date) -> None:
    """ "5 casual leave days end on 31 Dec": once per last day. Only to people who can see their balance."""
    if not visible(user, "leave"):
        return
    # Never earlier than reminders are remembered, or the same one would come twice
    soon = today + timedelta(days=min(cfg().leave.expiry_notice_days, cfg().reminders.keep_days))
    ends: dict[date, Decimal] = {}
    for lot in ledger.work_out(await ledger.rows_of(db, user.id, kind.id), today)[0]:
        if lot.expires_on and lot.expires_on <= soon:
            ends[lot.expires_on] = ends.get(lot.expires_on, ZERO) + lot.left
    for day, left in ends.items():
        if await sent_once(db, user.id, f"leave-ends:{kind.id}:{day}"):
            title = f"{float(left):g} days of {kind.name} end on {day:%d %b %Y}"
            notification_service.notify(
                db, [user.id], "leave.ending", title, "Use them before then.", "/employee/attendance"
            )


# ---------- Everyone ----------
async def _one(db: AsyncSession, user_id: int, rules: list, start: date, today: date) -> list[dict]:
    """Everything due for one person; the caller commits (or rolls back: the preview)."""
    user = await db.get(User, user_id, populate_existing=True)
    if user is None or user.status != "active":
        return []
    out = []
    for kind, policies in rules:
        if kind.departments and (user.branch or "") not in kind.departments:
            continue
        await ledger.lock(db, user.id, kind.id)
        given = await _give_due(db, user, kind, policies, start, today)
        await _close_cycles(
            db, user, kind, policies, start, today
        )  # after: a late run still owes the old cycle days
        await _end_days(db, user, kind, policies, today)
        await _warn(db, user, kind, today)
        out += [{"user_id": user.id, "name": user.name, "type": kind.name, **g} for g in given]
    return out


async def _rules(db: AsyncSession) -> list[tuple[LeaveType, list[LeavePolicy]]]:
    """The paid types in use that have a policy, each with its policies, newest first."""
    types = (
        await db.scalars(
            select(LeaveType)
            .where(LeaveType.paid, LeaveType.archived.is_(False))
            .order_by(LeaveType.id)  # the order locks are taken in
        )
    ).all()
    by_type: dict[int, list[LeavePolicy]] = {}
    for p in await db.scalars(select(LeavePolicy).order_by(LeavePolicy.effective_from.desc())):
        by_type.setdefault(p.leave_type_id, []).append(p)
    return [(t, by_type[t.id]) for t in types if t.id in by_type]


async def _people(db: AsyncSession) -> list[tuple[int, str]]:
    q = select(User.id, User.name).where(User.status == "active").order_by(User.id)
    return [tuple(r) for r in (await db.execute(q)).all()]


async def run(db: AsyncSession, today: date | None = None, only: set[int] | None = None) -> dict:
    """The run itself. `only`: just these people (the ones it failed for)."""
    today = today or today_local()
    start = await go_live(db)
    if start is None or start > today:
        return {"skipped": "balances have not started"}
    rules, people = await _rules(db), await _people(db)
    out = {"day": today.isoformat(), "people": 0, "credits": 0, "days": 0.0, "failed": []}
    for user_id, name in people:
        if only is not None and user_id not in only:
            continue
        try:
            async with AsyncSessionLocal() as mine:
                given = await _one(mine, user_id, rules, start, today)
                await mine.commit()
        except Exception:  # one person's problem never stops the others; HR sees the list
            log.exception("leave.credit_failed", extra={"user_id": user_id})
            out["failed"].append({"user_id": user_id, "name": name})
            continue
        out["people"] += 1
        out["credits"] += len(given)
        out["days"] = round(out["days"] + sum(g["days"] for g in given), 2)
    await db.execute(update(LeaveSettings).where(LeaveSettings.id == 1).values(last_run=out))
    return out


async def last_run(db: AsyncSession) -> dict | None:
    return await db.scalar(select(LeaveSettings.last_run).where(LeaveSettings.id == 1))


@job("leave_credits", any_time=True)
async def leave_credits(db: AsyncSession, today: date | None = None) -> dict:
    """Gives leave days that are due, carries over or ends old ones, and warns people whose days end soon."""
    today, before = today or today_local(), await last_run(db)
    if before and before["day"] == today.isoformat():
        if not before["failed"]:
            return {"skipped": "done today"}
        again = await run(db, today, {f["user_id"] for f in before["failed"]})
        done = {k: round(before[k] + again[k], 2) for k in ("people", "credits", "days")}
        both = again | done
        await db.execute(update(LeaveSettings).where(LeaveSettings.id == 1).values(last_run=both))
        return both
    return await run(db, today)


async def preview(db: AsyncSession) -> dict:
    """What the next run would give (before the go-live date: the run on that day). Nothing is saved."""
    start = await go_live(db)
    if start is None:
        raise AppError(422, "no_go_live", "Pick the day balances start first.")
    day = max(start, today_local())
    rules, people = await _rules(db), await _people(db)
    rows, failed = [], []
    for user_id, name in people:
        async with AsyncSessionLocal() as mine:
            try:
                rows += await _one(mine, user_id, rules, start, day)
            except Exception:
                log.exception("leave.preview_failed", extra={"user_id": user_id})
                failed.append({"user_id": user_id, "name": name})
            finally:
                await mine.rollback()
    q = select(User.name).where(User.status == "active", User.joined_on.is_(None)).order_by(User.name)
    no_policy = select(LeaveType.name).where(
        LeaveType.paid,
        LeaveType.archived.is_(False),
        LeaveType.id.not_in(select(LeavePolicy.leave_type_id)),
    )
    return {
        "day": day,
        "rows": rows,
        "failed": failed,
        "no_joining_date": list((await db.scalars(q)).all()),
        "no_policy": list((await db.scalars(no_policy)).all()),
    }


async def back_again(db: AsyncSession, user_id: int) -> None:
    """Switched on again: no credits for the time they were off. The caller commits."""
    if not is_live(await go_live(db)):
        return
    today = today_local()
    for i in (await db.scalars(select(LeaveType.id).where(LeaveType.paid))).all():
        await db.execute(
            insert(LeaveBalanceLock)
            .values(user_id=user_id, leave_type_id=i, credit_from=today)
            .on_conflict_do_update(index_elements=["user_id", "leave_type_id"], set_={"credit_from": today})
        )


async def grant(
    db: AsyncSession,
    actor: User,
    *,
    type_id: int,
    days: Decimal,
    effective_on: date,
    expires_on: date | None,
    reason: str,
    key: str,
    departments: list[str],
) -> dict:
    """A special company credit: the same days for everyone active (or these departments), all or nobody. The same
    `key` again changes nothing. Whoever gives it is left out unless they are an admin (as in ledger.adjust)."""
    q = select(User).where(User.status == "active").order_by(User.id)
    if departments:
        q = q.where(User.branch.in_(departments))
    people = [u for u in (await db.scalars(q)).all() if u.id != actor.id or actor.role == "admin"]
    if not people:
        raise AppError(422, "nobody", "Nobody is in these departments.")
    for u in people:
        await ledger.adjust(
            db,
            actor,
            user_id=u.id,
            type_id=type_id,
            add=True,
            days=days,
            effective_on=effective_on,
            expires_on=expires_on,
            reason=reason,
            key=f"grant-{key}",
            commit=False,
        )
    await db.commit()
    return {"people": len(people)}
