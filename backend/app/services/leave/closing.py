"""The end of leave: a cycle that closes (carry on, up to the limit; end; encash), credits past their last day, and leave of
a closed cycle that is cancelled later. The daily run (credits.py) and usage.py call this; the caller holds the lock."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.leave_ledger import LeaveBalanceLock, LeaveLedger, LeavePolicy, LeaveType
from app.models.user import User
from app.services.leave import ledger
from app.services.leave.schedule import DAY, add_months, cycle_of

ZERO = Decimal(0)


def policy_at(policies: list[LeavePolicy], day: date) -> LeavePolicy | None:
    """policies: newest first."""
    return next((p for p in policies if p.effective_from <= day), None)


def next_policy(policies: list[LeavePolicy], day: date) -> date | None:
    return min((p.effective_from for p in policies if p.effective_from > day), default=None)


async def close_cycles(
    db: AsyncSession, user: User, kind: LeaveType, policies: list[LeavePolicy], start: date, today: date
) -> None:
    """Every cycle that ended and is not closed yet. Once per cycle."""
    mine = (LeaveBalanceLock.user_id == user.id, LeaveBalanceLock.leave_type_id == kind.id)
    done = await db.scalar(select(LeaveBalanceLock.closed_until).where(*mine))
    day = max(start, done + DAY) if done else start
    while True:
        p = policy_at(policies, day)
        if p is None:
            day = next_policy(policies, day)
            if day is None or day > today:
                return
            continue
        end = cycle_of(p, day)[1]
        if end >= today:
            return
        await db.execute(update(LeaveBalanceLock).where(*mine).values(closed_until=end))
        await _close(db, user.id, kind.id, policy_at(policies, end), end)
        day = end + DAY


async def came_back(db: AsyncSession, user_id: int, type_id: int, back: list[tuple[date, Decimal]]) -> None:
    """Leave was cancelled: days (day of the leave, how many) are on their credits again. Those of a closed cycle meet its
    limit now, as they would have then."""
    done = await db.scalar(
        select(LeaveBalanceLock.closed_until).where(
            LeaveBalanceLock.user_id == user_id, LeaveBalanceLock.leave_type_id == type_id
        )
    )
    days = sum((n for day, n in back if done and day <= done), ZERO)
    if days <= 0:
        return
    q = (
        select(LeavePolicy)
        .where(LeavePolicy.leave_type_id == type_id, LeavePolicy.effective_from <= done)
        .order_by(LeavePolicy.effective_from.desc())
        .limit(1)
    )
    p = await db.scalar(q)
    if p is not None:
        await _close(db, user_id, type_id, p, done, days)


def _cash_room(p: LeavePolicy | None, rows: list[LeaveLedger], end: date) -> Decimal:
    """How many more days of the cycle that ends on this day may be encashed."""
    if p is None or p.unused not in ("encash", "mix"):
        return ZERO
    if p.encash_limit is None:
        return Decimal("Infinity")
    first = cycle_of(p, end)[0]
    done = -sum((r.days for r in rows if r.kind == "encashment" and first <= r.effective_on <= end), ZERO)
    return max(p.encash_limit - done, ZERO)


async def _drop(db: AsyncSession, row: dict, days: Decimal, room: Decimal, key: str) -> Decimal:
    """Days leave a credit: encashed as far as there is room, the rest ends. Returns the days encashed."""
    cash = min(days, room)
    if cash > 0:
        await ledger.post(db, **row, kind="encashment", days=-cash, key=key)
    if days > cash:
        await ledger.post(db, **row, kind="expiry", days=cash - days, key=key + (":x" if cash > 0 else ""))
    return cash


async def _close(
    db: AsyncSession, user_id: int, type_id: int, p: LeavePolicy, end: date, back: Decimal | None = None
) -> None:
    """Days without a last day of their own at the cycle's end. Carry: up to the limit, with a last day if HR set one; mix:
    what is above it is encashed, up to its own limit. Else a run's days end here (given while the policy still carried
    them); days HR gave by hand without a last day stay.
    `back`: closed before; only so many days came back since, so no more than that is taken now."""
    rows = await ledger.rows_of(db, user_id, type_id)
    carry, room = p.carries, _cash_room(p, rows, end)
    then = rows if back is None else [r for r in rows if r.effective_on <= end]
    by_run = {r.id for r in rows if r.kind == "auto_credit"}
    lots = [x for x in ledger.work_out(then, end)[0] if x.expires_on is None and (carry or x.id in by_run)]
    left_now = {x.id: x.left for x in ledger.work_out(rows, end)[0]}
    moved = [r for r in rows if r.kind == "carry_forward" and r.effective_on == end and r.credit_id]
    total = sum((x.left for x in lots), ZERO) - sum((r.days for r in moved), ZERO)
    if carry:
        over = max(total - p.carry_limit, ZERO) if p.carry_limit is not None else ZERO
    else:
        over = total
    if back is not None:
        over = min(over, back)
    carried = ZERO
    for lot in lots:
        row = {"user_id": user_id, "type_id": type_id, "credit_id": lot.id, "effective_on": end}
        # A second time for the same credit and cycle is a new row, not the same one again
        n = sum(1 for r in rows if r.credit_id == lot.id and r.effective_on == end and r.request_id is None)
        again = f":{n}" if n else ""
        free = min(lot.left, left_now.get(lot.id, ZERO))
        drop = min(over, free)
        over -= drop
        if drop:
            room -= await _drop(db, row, drop, room, f"over:{lot.id}:{end}{again}")
        keep = free - drop
        if carry and keep and p.carry_expires_months:
            await ledger.post(db, **row, kind="carry_forward", days=-keep, key=f"carry:{lot.id}:{end}{again}")
            carried += keep
    if carried:
        first = end + DAY
        n = sum(1 for r in rows if r.kind == "carry_forward" and r.effective_on == first and not r.credit_id)
        await ledger.post(
            db,
            user_id=user_id,
            type_id=type_id,
            kind="carry_forward",
            days=carried,
            effective_on=first,
            expires_on=add_months(first, p.carry_expires_months) - DAY,
            key=f"carry:{user_id}:{type_id}:{end}" + (f":{n}" if n else ""),
        )


async def end_days(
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
    rooms: dict[date, Decimal] = {}  # what may still be encashed, by the last day of the cycle
    for r in ended:
        left = r.days + sum((x.days for x in rows if x.credit_id == r.id), ZERO)
        if left <= 0:
            continue
        # An open advance gets them first: until today they were counted against it, so it must not come back as a debt
        left = await ledger.pay_back(db, user.id, kind.id, r.id, left)
        if left <= 0:
            continue
        p = policy_at(policies, r.expires_on)
        if r.expires_on not in rooms:
            rooms[r.expires_on] = _cash_room(p, rows, r.expires_on)
        encash = r.kind == "auto_credit" and p is not None and p.unused == "encash"
        before = sum(1 for x in rows if x.credit_id == r.id and x.kind in ("expiry", "encashment"))
        row = {"user_id": user.id, "type_id": kind.id, "credit_id": r.id, "effective_on": r.expires_on}
        # Leave cancelled later may bring some back: they end again, so the key counts
        cash = await _drop(db, row, left, rooms[r.expires_on] if encash else ZERO, f"end:{r.id}:{before}")
        rooms[r.expires_on] -= cash
