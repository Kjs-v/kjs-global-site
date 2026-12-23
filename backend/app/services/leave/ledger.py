"""The leave ledger: every balance is the sum of its rows. Rows are only ever added.

Days are taken from the credit that ends first, then from the oldest. Always lock() before reading a balance you are
about to use: two requests at once must not take the same days."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.models.leave_ledger import LeaveBalanceLock, LeaveLedger, LeaveType
from app.models.user import User
from app.services import audit_service
from app.services.leave.policies import go_live, is_live

CREDITS = ("auto_credit", "manual_credit", "carry_forward")  # rows that give days others can be taken from
KINDS = (*CREDITS, "manual_debit", "reserve", "release", "deduct", "reversal", "expiry", "encashment")
ZERO = Decimal(0)


@dataclass
class Lot:
    """What is left of one credit."""

    id: int
    left: Decimal
    effective_on: date
    expires_on: date | None
    pays_until: date | None = None  # it pays no advance for leave after this day (None: any)


async def lock(db: AsyncSession, user_id: int, type_id: int) -> None:
    """Held until the commit: anyone else changing this person's balance of this type waits here."""
    await db.execute(
        insert(LeaveBalanceLock).values(user_id=user_id, leave_type_id=type_id).on_conflict_do_nothing()
    )
    await db.execute(
        select(LeaveBalanceLock)
        .where(LeaveBalanceLock.user_id == user_id, LeaveBalanceLock.leave_type_id == type_id)
        .with_for_update()
    )


async def post(
    db: AsyncSession,
    *,
    user_id: int,
    type_id: int,
    kind: str,
    days: Decimal,
    effective_on: date,
    key: str,
    expires_on: date | None = None,
    credit_id: int | None = None,
    period_end: date | None = None,
    request_id: int | None = None,
    reason: str = "",
    by: int | None = None,
    own_year: bool = False,
) -> int | None:
    """Adds one row; its id, or None if this key was already saved (nothing is added twice). The caller commits."""
    if kind not in KINDS:
        raise ValueError(f"unknown ledger kind {kind!r}")
    return await db.scalar(
        insert(LeaveLedger)
        .values(
            user_id=user_id,
            leave_type_id=type_id,
            kind=kind,
            days=days,
            effective_on=effective_on,
            expires_on=expires_on,
            credit_id=credit_id,
            period_end=period_end,
            request_id=request_id,
            reason=reason,
            created_by=by,
            idempotency_key=key,
            own_year=own_year,
        )
        .on_conflict_do_nothing(index_elements=["idempotency_key"])
        .returning(LeaveLedger.id)
    )


async def rows_of(db: AsyncSession, user_id: int, type_id: int | None = None) -> list[LeaveLedger]:
    q = select(LeaveLedger).where(LeaveLedger.user_id == user_id).order_by(LeaveLedger.id)
    if type_id is not None:
        q = q.where(LeaveLedger.leave_type_id == type_id)
    return list((await db.scalars(q)).all())


def work_out(rows: list[LeaveLedger], on: date) -> tuple[list[Lot], Decimal]:
    """(the credits usable on this day with what is left, first to use first; the advance they don't cover)."""
    left: dict[int, Decimal] = {}
    # An advance has no credit of its own: the credits below fill it up. By the day of that leave
    owed: dict[date, Decimal] = defaultdict(lambda: ZERO)
    for r in rows:
        if r.credit_id is None and r.kind in CREDITS:  # days carried on leave the old credit: a debit on it
            left[r.id] = left.get(r.id, ZERO) + r.days
        elif r.credit_id is not None:
            left[r.credit_id] = left.get(r.credit_id, ZERO) + r.days
        else:
            owed[r.effective_on] -= r.days
    lots = [
        Lot(r.id, left[r.id], r.effective_on, r.expires_on, r.expires_on if r.own_year else None)
        for r in rows
        if r.credit_id is None
        and r.kind in CREDITS
        and r.effective_on <= on
        and (r.expires_on is None or r.expires_on >= on)
    ]
    lots.sort(key=lambda x: (x.expires_on or date.max, x.effective_on, x.id))
    for lot in lots:
        for day in sorted(owed):
            paid = min(owed[day], lot.left)
            if paid > 0 and (lot.pays_until is None or day <= lot.pays_until):
                lot.left -= paid
                owed[day] -= paid
    return [x for x in lots if x.left > 0], max(sum(owed.values(), ZERO), ZERO)


async def available(db: AsyncSession, user_id: int, type_id: int, on: date | None = None) -> Decimal:
    lots, owed = work_out(await rows_of(db, user_id, type_id), on or today_local())
    return sum((x.left for x in lots), ZERO) - owed


async def take(
    db: AsyncSession,
    *,
    user_id: int,
    type_id: int,
    kind: str,
    days: Decimal,
    on: date,
    key: str,
    request_id: int | None = None,
    reason: str = "",
    by: int | None = None,
) -> Decimal:
    """Takes up to `days` from the credits usable on `on`, one row per credit. Returns the days it could NOT take (0 = all
    of them). Call lock() first."""
    lots, _ = work_out(await rows_of(db, user_id, type_id), on)
    for lot in lots:
        if days <= 0:
            break
        part = min(days, lot.left)
        await post(
            db,
            user_id=user_id,
            type_id=type_id,
            kind=kind,
            days=-part,
            effective_on=on,
            key=f"{key}:{lot.id}",
            credit_id=lot.id,
            request_id=request_id,
            reason=reason,
            by=by,
        )
        days -= part
    return max(days, ZERO)


async def give(db: AsyncSession, *, kind: str, days: Decimal, **row) -> int | None:
    """post() for new days: they pay back an open advance first. Call lock() before. None = this key was saved already."""
    credit = await post(db, kind=kind, days=days, **row)
    if credit is not None:
        await pay_back(db, row["user_id"], row["type_id"], credit, days)
    return credit


async def pay_back(db: AsyncSession, user_id: int, type_id: int, credit: int, days: Decimal) -> Decimal:
    """Uses up to `days` of this credit for the open advances, oldest first. Returns the days it did not need."""
    rows = await rows_of(db, user_id, type_id)
    given_back = {r.idempotency_key for r in rows if r.kind == "reversal"}
    until = next((r.expires_on for r in rows if r.id == credit and r.own_year), None)
    for r in rows:
        if days <= 0:
            break
        if r.kind != "deduct" or r.credit_id is not None or f"reversal:{r.id}" in given_back:
            continue
        if until and r.effective_on > until:
            continue
        # The advance row goes back and is taken again from this credit, so cancelling that leave gives this credit back
        paid = min(days, -r.days)
        days -= paid
        same = {
            "user_id": r.user_id,
            "type_id": r.leave_type_id,
            "effective_on": r.effective_on,
            "request_id": r.request_id,
            "reason": "Advance paid back",
        }
        await post(db, **same, kind="reversal", days=-r.days, key=f"reversal:{r.id}")
        key = f"payback:{r.id}:{credit}"
        await post(db, **same, kind="deduct", days=-paid, credit_id=credit, key=key)
        if paid < -r.days:
            await post(db, **same, kind="deduct", days=r.days + paid, key=key + ":rest")
    return max(days, ZERO)


async def balances(db: AsyncSession, user_id: int) -> list[dict]:
    types = (await db.scalars(select(LeaveType).order_by(LeaveType.sort_order, LeaveType.id))).all()
    return lines(list(types), await rows_of(db, user_id), today_local())


def lines(types: list[LeaveType], all_rows: list[LeaveLedger], today: date) -> list[dict]:
    """One person's balance: a line per paid type that is in use, or has something left on it."""
    rows: dict[int, list[LeaveLedger]] = defaultdict(list)
    for r in all_rows:
        rows[r.leave_type_id].append(r)
    out = []
    for t in types:
        mine = rows.get(t.id, [])
        if not t.paid or (t.archived and not mine):
            continue
        lots, owed = work_out(mine, today)

        def total(*kinds: str, mine=mine) -> Decimal:
            return sum((r.days for r in mine if r.kind in kinds), ZERO)

        ending = next((x for x in lots if x.expires_on), None)
        out.append(
            {
                "type_id": t.id,
                "code": t.code,
                "name": t.name,
                "available": float(sum((x.left for x in lots), ZERO) - owed),
                "pending": float(-total("reserve", "release")),
                "used": float(-total("deduct", "reversal")),
                "next_expiry": {"on": ending.expires_on, "days": float(ending.left)} if ending else None,
            }
        )
    return out


async def history(db: AsyncSession, user_id: int, page: int) -> dict:
    size = cfg().leave.ledger_page_size
    total = await db.scalar(
        select(func.count()).select_from(LeaveLedger).where(LeaveLedger.user_id == user_id)
    )
    rows = (
        await db.execute(
            select(LeaveLedger, LeaveType.name, User.name)
            .join(LeaveType, LeaveType.id == LeaveLedger.leave_type_id)
            .outerjoin(User, User.id == LeaveLedger.created_by)
            .where(LeaveLedger.user_id == user_id)
            .order_by(LeaveLedger.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()
    return {
        "page": page,
        "pages": max(1, -(-total // size)),
        "rows": [
            {
                "id": r.id,
                "type": type_name,
                "kind": r.kind,
                "days": float(r.days),
                "effective_on": r.effective_on,
                "expires_on": r.expires_on,
                "request_id": r.request_id,
                "reason": r.reason,
                "by": by,
                "created_at": r.created_at,
            }
            for r, type_name, by in rows
        ],
    }


async def adjust(
    db: AsyncSession,
    actor: User,
    *,
    user_id: int,
    type_id: int,
    add: bool,
    days: Decimal,
    effective_on: date,
    expires_on: date | None,
    reason: str,
    key: str,
    commit: bool = True,
) -> list[dict]:
    """HR adds or takes days by hand. The same `key` again (a double click, a retry) changes nothing."""
    if user_id == actor.id and actor.role != "admin":
        raise AppError(403, "own_balance", "Someone else must change your own leave balance.")
    most = cfg().leave.adjust_max_days
    if not 0 < days <= most:
        raise AppError(422, "bad_days", f"Days must be more than 0 and at most {most}.", {"max": most})
    person = await get_or_404(db, User, user_id, "User not found.")
    if person.status != "active":
        raise AppError(422, "bad_user", "Pick an active colleague.")
    leave_type = await get_or_404(db, LeaveType, type_id, "Leave type not found.")
    if not leave_type.paid:
        raise AppError(422, "no_balance", "Unpaid leave has no balance.")
    start = await go_live(db)
    if not is_live(start):
        raise AppError(422, "not_live", "Balances have not started yet: they start on the go-live date.")
    if effective_on < start:
        raise AppError(422, "before_go_live", f"Balances start on {start:%d %b %Y}: pick that day or later.")
    if expires_on and (not add or expires_on < effective_on):
        raise AppError(422, "bad_expiry", "Only added days can end, and not before they start.")
    if not add and effective_on > today_local():
        raise AppError(422, "future_day", "Days can be taken today or for an earlier day.")

    await lock(db, user_id, type_id)
    key = f"adjust:{actor.id}:{user_id}:{type_id}:{key}"
    done = await db.scalar(select(LeaveLedger.id).where(LeaveLedger.idempotency_key.startswith(key + ":")))
    if done is None:
        row = {"user_id": user_id, "type_id": type_id, "reason": reason, "by": actor.id}
        if add:
            await give(
                db,
                **row,
                kind="manual_credit",
                days=days,
                effective_on=effective_on,
                expires_on=expires_on,
                key=key + ":0",
            )
        elif await take(db, **row, kind="manual_debit", days=days, on=effective_on, key=key):
            raise AppError(409, "not_enough", "They don't have that many days left.")
        audit_service.record(
            db,
            actor=actor,
            action="leave.adjusted",
            entity_type="user",
            entity_id=user_id,  # the reason stays in the ledger: it may be about someone's health
            after={"type": leave_type.code, "days": str(days if add else -days), "from": str(effective_on)},
        )
        if commit:
            await db.commit()
    return await balances(db, user_id) if commit else []
