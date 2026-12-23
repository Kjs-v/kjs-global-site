"""What a leave request does to the balance and to the attendance.

Counted: asked for once balances have started (the go-live date), and only its days from that date on. Asking reserves
the days; HR's yes takes them (worked out again: holidays and credits may have changed); a no gives them back. Days the
balance does not cover never stop a request: HR splits them into unpaid and advance. An advance takes the balance below
0 and the next credits fill it. The `leave` switch only hides balances: this runs whatever it says."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.attendance import Attendance
from app.models.leave import LeaveDay, LeaveRequest
from app.models.leave_ledger import LeaveLedger, LeaveType
from app.models.user import User
from app.services.calendar_service import CalendarService, holiday_set
from app.services.leave import ledger
from app.services.leave.closing import came_back
from app.services.leave.policies import go_live, is_live, policy_on

ZERO = Decimal(0)
Days = list[tuple[date, Decimal]]


async def type_of(db: AsyncSession, code: str) -> LeaveType | None:
    return await db.scalar(select(LeaveType).where(LeaveType.code == code))


async def replaced(db: AsyncSession, req: LeaveRequest) -> LeaveRequest | None:
    """The approved leave this request changes the dates of (None: a new leave, or that one was cancelled since)."""
    if req.replaces_id is None:
        return None
    old = await db.get(LeaveRequest, req.replaces_id, with_for_update=True, populate_existing=True)
    return old if old and old.status == "approved" else None


async def _working(db: AsyncSession, first: date, last: date, half: bool, start: date) -> Days:
    """The working days from go-live on, half a day as 0.5."""
    holidays = await holiday_set(db, first.year, last.year)
    out, day = [], max(first, start)
    while day <= last:
        if CalendarService.is_working_day(day, holidays):
            out.append((day, Decimal("0.5") if half else Decimal(1)))
        day += timedelta(days=1)
    return out


def cover(rows: list[LeaveLedger], days: Days) -> tuple[list[tuple[date, int, Decimal]], Days]:
    """Which credit pays for which day (first to end, first used), and the days or halves no credit covers."""
    rows, takes, short = list(rows), [], []
    for day, need in days:
        for lot in ledger.work_out(rows, day)[0]:
            part = min(need, lot.left)
            if part <= 0:
                break
            takes.append((day, lot.id, part))
            rows.append(
                LeaveLedger(kind="reserve", days=-part, credit_id=lot.id)
            )  # never saved: only counted here
            need -= part
        if need > 0:
            short.append((day, need))
    return takes, short


async def check(
    db: AsyncSession,
    user: User,
    code: str,
    first: date,
    last: date,
    half: bool,
    old: LeaveRequest | None = None,
) -> dict:
    """What the form says before it is sent. Nothing is saved."""
    start, kind = await go_live(db), await type_of(db, code)
    if not is_live(start) or kind is None:
        return {"counted": False, "days": 0.0, "covered": 0.0, "short": 0.0}
    days = await _working(db, first, last, half, start)
    total = sum((n for _, n in days), ZERO)
    short = ZERO
    if kind.paid:
        rows = await ledger.rows_of(db, user.id, kind.id)
        short = sum((n for _, n in cover(_without(rows, old), days)[1]), ZERO)
    return {"counted": True, "days": float(total), "covered": float(total - short), "short": float(short)}


def _without(rows: list[LeaveLedger], old: LeaveRequest | None) -> list[LeaveLedger]:
    return [r for r in rows if old is None or r.request_id != old.id]


def _add_days(db: AsyncSession, req: LeaveRequest, parts: list[tuple[date, Decimal]], how: str) -> None:
    by_day: dict[date, Decimal] = defaultdict(lambda: ZERO)
    for day, n in parts:
        by_day[day] += n
    for day, n in by_day.items():
        db.add(LeaveDay(request_id=req.id, day=day, days=n, how=how))


async def reserve(db: AsyncSession, req: LeaveRequest, old: LeaveRequest | None = None) -> None:
    """The request was sent. `old`: the approved leave it changes: that one keeps its days until HR's yes, so only the
    days on top of it are reserved."""
    start, kind = await go_live(db), await type_of(db, req.leave_type)
    if not is_live(start) or kind is None:
        return
    req.counted = True
    days = await _working(db, req.start_date, req.end_date, req.is_half_day, start)
    if not kind.paid:
        return _add_days(db, req, days, "unpaid")
    await ledger.lock(db, req.user_id, kind.id)
    rows = await ledger.rows_of(db, req.user_id, kind.id)
    takes, short = cover(_without(rows, old), days)
    _add_days(db, req, [(d, n) for d, _, n in takes], "paid")
    _add_days(db, req, short, "short")
    held: dict[int | None, Decimal] = defaultdict(lambda: ZERO)  # by credit: only those same days come back
    for r in rows:
        if old and r.request_id == old.id:
            held[r.credit_id] -= r.days
    for day, credit, part in takes:
        skip = max(min(held[credit], part), ZERO)
        held[credit] -= skip
        if part > skip:
            await ledger.post(
                db,
                user_id=req.user_id,
                type_id=kind.id,
                kind="reserve",
                days=skip - part,
                effective_on=day,
                credit_id=credit,
                request_id=req.id,
                key=f"reserve:{req.id}:{day}:{credit}",
            )


async def _undo(
    db: AsyncSession, req: LeaveRequest, back: str, by: User | None, day: date | None = None
) -> dict[int, list[tuple[date, Decimal]]]:
    """Gives days back to the credit they came from: release (reserved), reversal (taken). Never the same twice.
    Returns what went back now, by type."""
    given: dict[int, list[tuple[date, Decimal]]] = defaultdict(list)
    source = {"release": "reserve", "reversal": "deduct"}[back]
    q = select(LeaveLedger).where(LeaveLedger.request_id == req.id, LeaveLedger.kind == source)
    if day is not None:
        q = q.where(LeaveLedger.effective_on == day)
    for r in (await db.scalars(q.order_by(LeaveLedger.id))).all():
        new = await ledger.post(
            db,
            user_id=r.user_id,
            type_id=r.leave_type_id,
            kind=back,
            days=-r.days,
            effective_on=r.effective_on,
            credit_id=r.credit_id,
            request_id=req.id,
            by=by.id if by else None,
            key=f"{back}:{r.id}",
        )
        if new and r.credit_id:
            given[r.leave_type_id].append((r.effective_on, -r.days))
    return given


async def _lock(db: AsyncSession, user_id: int, codes: set[str]) -> None:
    ids = await db.scalars(select(LeaveType.id).where(LeaveType.code.in_(codes)).order_by(LeaveType.id))
    for i in ids.all():  # always in this order: two changes never wait for each other
        await ledger.lock(db, user_id, i)


async def release(db: AsyncSession, req: LeaveRequest, by: User | None) -> None:
    """Rejected, or cancelled while it waited."""
    if req.counted:
        await _lock(db, req.user_id, {req.leave_type})
        await _undo(db, req, "release", by)


async def reverse(db: AsyncSession, req: LeaveRequest, by: User | None, day: date | None = None) -> None:
    """Approved leave cancelled, or one of its days became a holiday."""
    if req.counted:
        await _lock(db, req.user_id, {req.leave_type})
        for type_id, back in (await _undo(db, req, "reversal", by, day)).items():
            await came_back(db, req.user_id, type_id, back)


async def settle(
    db: AsyncSession,
    req: LeaveRequest,
    old: LeaveRequest | None,
    hr: User,
    unpaid: Decimal | None,
    advance: Decimal | None,
) -> None:
    """HR's yes: what was reserved (and what `old` took) goes back, then the days are taken for good."""
    codes = {r.leave_type for r in (req, old) if r and r.counted}
    if codes:
        await _lock(db, req.user_id, codes)
    given = await _undo(db, old, "reversal", hr) if old and old.counted else {}
    if req.counted:
        await _take(db, req, hr, unpaid, advance)
    for type_id, back in given.items():  # after the new days took theirs
        await came_back(db, req.user_id, type_id, back)


async def _take(
    db: AsyncSession, req: LeaveRequest, hr: User, unpaid: Decimal | None, advance: Decimal | None
) -> None:
    await _undo(db, req, "release", hr)
    await db.execute(delete(LeaveDay).where(LeaveDay.request_id == req.id))
    kind = await type_of(db, req.leave_type)
    days = await _working(db, req.start_date, req.end_date, req.is_half_day, await go_live(db))
    if not kind.paid:
        return _add_days(db, req, days, "unpaid")
    takes, short = cover(await ledger.rows_of(db, req.user_id, kind.id), days)
    total = sum((n for _, n in short), ZERO)
    unpaid, advance = unpaid or ZERO, advance or ZERO
    if min(unpaid, advance) < 0 or unpaid + advance != total:
        raise AppError(
            422,
            "split_needed",
            f"The balance does not cover {float(total):g} of these days: say how many are unpaid and how many are an "
            "advance."
            if total
            else "The balance covers all of these days now. Load the page again.",
            {"short": float(total)},
        )
    if advance:
        rules = await policy_on(db, kind.id, req.start_date)
        if rules is None or not rules.allow_advance:
            raise AppError(
                422, "no_advance", f"{kind.name} does not allow an advance: make these days unpaid."
            )
    row = {"user_id": req.user_id, "type_id": kind.id, "kind": "deduct", "request_id": req.id, "by": hr.id}
    for day, credit, part in takes:
        key = f"deduct:{req.id}:{day}:{credit}"
        await ledger.post(db, **row, days=-part, effective_on=day, credit_id=credit, key=key)
    _add_days(db, req, [(d, n) for d, _, n in takes], "paid")
    ahead, without = [], []
    for day, need in short:  # the first ones are the advance
        part = min(advance, need)
        advance -= part
        if part:
            ahead.append((day, part))
            await ledger.post(db, **row, days=-part, effective_on=day, key=f"deduct:{req.id}:{day}:advance")
        if need > part:
            without.append((day, need - part))
    _add_days(db, req, ahead, "advance")
    _add_days(db, req, without, "unpaid")


async def split_of(db: AsyncSession, reqs: list[LeaveRequest]) -> dict[int, dict]:
    """Counted requests: {paid, unpaid, advance, short} in days. short = HR has not split them yet."""
    ids = [r.id for r in reqs if r.counted]
    if not ids:
        return {}
    out = {i: {"split": dict.fromkeys(("paid", "unpaid", "advance", "short"), 0.0)} for i in ids}
    q = select(LeaveDay.request_id, LeaveDay.how, func.sum(LeaveDay.days)).where(LeaveDay.request_id.in_(ids))
    for i, how, n in (await db.execute(q.group_by(LeaveDay.request_id, LeaveDay.how))).all():
        out[i]["split"][how] = float(n)
    for r in reqs:
        if r.counted and r.status == "pending":
            out[r.id]["split"] |= await _split_now(db, r)
    return out


async def _split_now(db: AsyncSession, req: LeaveRequest) -> dict[str, float]:
    """What the balance covers of a waiting request today: the same sum as settle(), or HR would be asked to split days
    that a new credit, a holiday or other leave has changed since it was sent. Nothing is saved."""
    kind = await type_of(db, req.leave_type)
    if not kind.paid:
        return {}
    old = await db.get(LeaveRequest, req.replaces_id) if req.replaces_id else None
    own = {req.id} | ({old.id} if old and old.status == "approved" else set())
    rows = [r for r in await ledger.rows_of(db, req.user_id, kind.id) if r.request_id not in own]
    days = await _working(db, req.start_date, req.end_date, req.is_half_day, await go_live(db))
    takes, short = cover(rows, days)
    return {"paid": float(sum(n for _, _, n in takes)), "short": float(sum(n for _, n in short))}


# ---------- Attendance ----------
async def mark_attendance(db: AsyncSession, req: LeaveRequest) -> None:
    """After HR's yes: the working days become leave (or half_day). A day with a punch is never touched."""
    holidays = await holiday_set(db, req.start_date.year, req.end_date.year)
    day = req.start_date
    while day <= req.end_date:
        if CalendarService.is_working_day(day, holidays):
            await mark_day(db, req, day)
        day += timedelta(days=1)
    # "Receiving tasks" is NOT switched off: nothing switched it back on after the leave. Auto-assign skips anyone with
    # approved leave today instead.


async def mark_day(db: AsyncSession, req: LeaveRequest, day: date) -> None:
    """One working day of approved leave. The caller knows that it is one."""
    status = "half_day" if req.is_half_day else "leave"
    att = await db.scalar(select(Attendance).where(Attendance.user_id == req.user_id, Attendance.day == day))
    if att is None:
        db.add(Attendance(user_id=req.user_id, day=day, status=status, source="leave"))
    elif att.check_in_at is None:
        att.status, att.source = status, "leave"


async def clear_attendance(db: AsyncSession, req: LeaveRequest, day: date | None = None) -> None:
    """The leave is off (or this one day of it): the rows it made go. A day with a punch is never touched."""
    await db.execute(
        delete(Attendance).where(
            Attendance.user_id == req.user_id,
            Attendance.day.between(day or req.start_date, day or req.end_date),
            Attendance.source == "leave",
            Attendance.check_in_at.is_(None),
        )
    )
