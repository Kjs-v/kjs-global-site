"""The leave run: gives the days that are due, closes ended cycles (closing.py), and says when days are about to end. Once a day for everyone; people it failed for are tried again on the next tick.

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
from app.services.leave.closing import close_cycles, end_days, next_policy, policy_at
from app.services.leave.policies import go_live
from app.services.leave.schedule import DAY, after_months, period_at, share
from app.services.reminder_service import sent_once

log = logging.getLogger(__name__)
ZERO = Decimal(0)
OUT = date(9999, 12, 31)  # credit_from of someone whose department does not have the type


# ---------- One person, one type (the caller holds the lock) ----------
async def _paid_until(db: AsyncSession, user_id: int, type_id: int) -> date | None:
    return await db.scalar(
        select(func.max(LeaveLedger.period_end)).where(
            LeaveLedger.user_id == user_id, LeaveLedger.leave_type_id == type_id
        )
    )


async def _credit_from(db: AsyncSession, user_id: int, type_id: int) -> date | None:
    return await db.scalar(
        select(LeaveBalanceLock.credit_from).where(
            LeaveBalanceLock.user_id == user_id, LeaveBalanceLock.leave_type_id == type_id
        )
    )


async def _from(db: AsyncSession, user: User, kind: LeaveType, start: date) -> tuple[date, date]:
    """(the first day not paid for yet, the first day this person may have this type)."""
    joined = user.joined_on or start
    works_from = after_months(joined, kind.min_service_months) if kind.min_service_months else joined
    paid = await _paid_until(db, user.id, kind.id)
    back = await _credit_from(db, user.id, kind.id)
    return max(d for d in (start, back, paid + DAY if paid else None) if d), works_from


async def _give_due(
    db: AsyncSession, user: User, kind: LeaveType, policies: list[LeavePolicy], start: date, today: date
) -> list[dict]:
    day, works_from = await _from(db, user, kind, start)
    given = []
    while day <= today:
        p = policy_at(policies, day)
        if p is None:
            day = next_policy(policies, day)
            if day is None:
                break
            continue
        period = period_at(p, day, works_from)
        due = max(day, works_from) if p.timing == "upfront" else period.end
        if works_from > period.end:  # not here yet, or not long enough
            day = period.end + DAY
            continue
        if due > today:
            break
        first = max(day, works_from) if p.prorate else day
        days = share(period, first)
        if days > 0:
            # What ended before this day first: old days pay an open advance and meet the limit, not the new ones
            await close_cycles(db, user, kind, policies, start, due)
            await end_days(db, user, kind, policies, due)
            ends = None if p.carries else period.cycle_end
            new = await ledger.give(
                db,
                user_id=user.id,
                type_id=kind.id,
                kind="auto_credit",
                days=days,
                effective_on=due,
                expires_on=ends,
                own_year=bool(ends) and not p.pay_next_year,
                period_end=period.end,
                key=f"credit:{user.id}:{kind.id}:{period.end}",
            )
            if new:
                given.append({"days": float(days), "on": due, "ends": ends, "until": period.end})
        day = period.end + DAY
    return given


async def _give_earned(
    db: AsyncSession, user: User, kind: LeaveType, policies: list[LeavePolicy], start: date, last: date
) -> None:
    """They stop getting this type after `last`: what is due, and for days given at a period's end the part of the open
    period they have worked for."""
    await _give_due(db, user, kind, policies, start, last)
    day, works_from = await _from(db, user, kind, start)
    first, p = max(day, works_from), policy_at(policies, day)
    if p is None or p.timing == "upfront" or first > last:
        return
    period = period_at(p, day, works_from)
    days = share(period, first, last)
    if days > 0:
        await ledger.give(
            db,
            user_id=user.id,
            type_id=kind.id,
            kind="auto_credit",
            days=days,
            effective_on=last,
            expires_on=None if p.carries else period.cycle_end,
            own_year=not p.carries and not p.pay_next_year,
            period_end=last,
            key=f"credit:{user.id}:{kind.id}:{last}",
        )


def _gets(user: User, kind: LeaveType) -> bool:
    return not kind.departments or (user.branch or "") in kind.departments


async def _not_before(db: AsyncSession, user_id: int, type_id: int, day: date) -> None:
    """No credits for days before this one."""
    await db.execute(
        insert(LeaveBalanceLock)
        .values(user_id=user_id, leave_type_id=type_id, credit_from=day)
        .on_conflict_do_update(index_elements=["user_id", "leave_type_id"], set_={"credit_from": day})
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
        await ledger.lock(db, user.id, kind.id)
        seen = await _credit_from(db, user.id, kind.id)  # None: no run has seen them have this type
        if not _gets(user, kind):
            # Not their department's (any more): once, what they earned while it was. Nothing for the time they are out
            if seen != OUT:
                if seen:
                    await _give_earned(db, user, kind, policies, start, today - DAY)
                await _not_before(db, user.id, kind.id, OUT)
            continue
        if seen is None or seen == OUT:  # OUT: in (again), from today on
            await _not_before(db, user.id, kind.id, today if seen else start)
        given = await _give_due(db, user, kind, policies, start, today)
        await close_cycles(
            db, user, kind, policies, start, today
        )  # after: a late run still owes the old cycle days
        await end_days(db, user, kind, policies, today)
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


async def switched_off(db: AsyncSession, user: User, today: date | None = None) -> None:
    """Their account goes off: they keep what they earned until today. The caller commits."""
    start, today = await go_live(db), today or today_local()
    if start is None or start > today:
        return
    for kind, policies in await _rules(db):
        if _gets(user, kind):
            await ledger.lock(db, user.id, kind.id)
            await _give_earned(db, user, kind, policies, start, today)


async def back_again(db: AsyncSession, user_id: int, today: date | None = None) -> None:
    """Switched on again: no credits for the time they were off. The caller commits."""
    start, today = await go_live(db), today or today_local()
    if start is None or start > today:
        return
    for i in (await db.scalars(select(LeaveType.id).where(LeaveType.paid).order_by(LeaveType.id))).all():
        if await _credit_from(db, user_id, i) != OUT:  # out: the run sees to it when they are in again
            await _not_before(db, user_id, i, today)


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
