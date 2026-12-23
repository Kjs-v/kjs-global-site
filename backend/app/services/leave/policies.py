"""Leave types, their policies (versions) and the go-live date. HR edits all of it in the portal; nothing here has a
number of days of its own."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.models.leave_ledger import LeaveLedger, LeavePolicy, LeaveSettings, LeaveType
from app.models.user import User
from app.services import audit_service

POLICY_FIELDS = (
    "effective_from",
    "entitlement",
    "cycle_start_month",
    "credit_every",
    "credit_months",
    "every_days",
    "credit_days",
    "timing",
    "prorate",
    "unused",
    "carry_limit",
    "carry_expires_months",
    "encash_limit",
    "pay_next_year",
    "allow_advance",
)
TYPE_FIELDS = (
    "name",
    "paid",
    "half_day",
    "needs_document",
    "archived",
    "departments",
    "min_service_months",
    "sort_order",
)


def _plain(v):
    """For the audit log and the answers: Decimal and date as JSON can hold them."""
    return float(v) if isinstance(v, Decimal) else v.isoformat() if isinstance(v, date) else v


# ---------- Go-live ----------
async def go_live(db: AsyncSession) -> date | None:
    return await db.scalar(select(LeaveSettings.go_live).where(LeaveSettings.id == 1))


def is_live(start: date | None) -> bool:
    return start is not None and start <= today_local()


async def set_go_live(db: AsyncSession, actor: User, day: date) -> date:
    """The day balances start. It must be ahead, and can change only until it comes: credits are counted from it."""
    await db.execute(insert(LeaveSettings).values(id=1).on_conflict_do_nothing())
    row = await db.get(LeaveSettings, 1, with_for_update=True, populate_existing=True)
    if is_live(row.go_live):
        raise AppError(
            409, "already_live", f"Balances started on {row.go_live:%d %b %Y}: it can't change now."
        )
    if day <= today_local():
        raise AppError(422, "bad_go_live", "Pick a day after today.")
    before, row.go_live, row.updated_by = row.go_live, day, actor.id
    audit_service.record(
        db,
        actor=actor,
        action="leave.go_live_set",
        entity_type="leave_settings",
        entity_id=1,
        before={"go_live": _plain(before)},
        after={"go_live": _plain(day)},
    )
    await db.commit()
    return day


# ---------- Types ----------
def type_out(t: LeaveType) -> dict:
    return {"id": t.id, "code": t.code, **{f: getattr(t, f) for f in TYPE_FIELDS}}


async def list_types(db: AsyncSession) -> list[dict]:
    rows = await db.scalars(
        select(LeaveType).order_by(LeaveType.archived, LeaveType.sort_order, LeaveType.id)
    )
    return [type_out(t) for t in rows]


async def add_type(db: AsyncSession, actor: User, code: str, values: dict) -> dict:
    new = await db.scalar(
        insert(LeaveType)
        .values(code=code, **values)
        .on_conflict_do_nothing(index_elements=["code"])
        .returning(LeaveType.id)
    )
    if new is None:
        raise AppError(409, "code_taken", "There is already a leave type with this code.")
    t = await db.get(LeaveType, new)
    audit_service.record(
        db,
        actor=actor,
        action="leave.type_added",
        entity_type="leave_type",
        entity_id=t.id,
        after=type_out(t),
    )
    await db.commit()
    return type_out(t)


async def edit_type(db: AsyncSession, actor: User, type_id: int, values: dict) -> dict:
    """Only what was sent changes. The code never does (old requests carry it)."""
    t = await get_or_404(
        db, LeaveType, type_id, "Leave type not found.", with_for_update=True, populate_existing=True
    )
    if values.get("paid", t.paid) != t.paid:
        used = await db.scalar(select(LeaveLedger.id).where(LeaveLedger.leave_type_id == t.id).limit(1))
        ruled = await db.scalar(select(LeavePolicy.id).where(LeavePolicy.leave_type_id == t.id).limit(1))
        if used or ruled:
            raise AppError(
                409,
                "type_in_use",
                "This type has a policy or balances: make a new type instead of changing it.",
            )
    before = type_out(t)
    for f, v in values.items():
        setattr(t, f, v)
    after = type_out(t)
    if after != before:
        audit_service.record(
            db,
            actor=actor,
            action="leave.type_changed",
            entity_type="leave_type",
            entity_id=t.id,
            before=before,
            after=after,
        )
    await db.commit()
    return after


# ---------- Policies ----------
def policy_out(p: LeavePolicy) -> dict:
    return {"id": p.id, "leave_type_id": p.leave_type_id, **{f: _plain(getattr(p, f)) for f in POLICY_FIELDS}}


async def list_policies(db: AsyncSession, type_id: int) -> list[dict]:
    await get_or_404(db, LeaveType, type_id, "Leave type not found.")
    q = (
        select(LeavePolicy)
        .where(LeavePolicy.leave_type_id == type_id)
        .order_by(LeavePolicy.effective_from.desc())
    )
    return [policy_out(p) for p in await db.scalars(q)]


async def policy_on(db: AsyncSession, type_id: int, day: date) -> LeavePolicy | None:
    """The version that applies on this day (None = HR hasn't set one from then)."""
    return await db.scalar(
        select(LeavePolicy)
        .where(LeavePolicy.leave_type_id == type_id, LeavePolicy.effective_from <= day)
        .order_by(LeavePolicy.effective_from.desc())
        .limit(1)
    )


async def add_policy(db: AsyncSession, actor: User, type_id: int, values: dict) -> dict:
    t = await get_or_404(
        db, LeaveType, type_id, "Leave type not found.", with_for_update=True, populate_existing=True
    )
    if not t.paid:
        raise AppError(422, "no_balance", "Unpaid leave has no balance, so it needs no policy.")
    day = values["effective_from"]
    if is_live(await go_live(db)) and day < today_local():
        raise AppError(
            422, "past_policy", "A new policy starts today or later: days already given never change."
        )
    taken = await db.scalar(
        select(LeavePolicy.id).where(LeavePolicy.leave_type_id == type_id, LeavePolicy.effective_from == day)
    )
    if taken:
        raise AppError(
            409, "same_day", "There is already a policy from this day: remove it first, or pick another."
        )
    p = LeavePolicy(leave_type_id=type_id, created_by=actor.id, **values)
    db.add(p)
    await db.flush()
    audit_service.record(
        db,
        actor=actor,
        action="leave.policy_added",
        entity_type="leave_policy",
        entity_id=p.id,
        after={"type": t.code, **policy_out(p)},
    )
    await db.commit()
    return policy_out(p)


async def remove_policy(db: AsyncSession, actor: User, policy_id: int) -> None:
    """Only a version that never applied: a typo can be put right, history can't be changed."""
    p = await get_or_404(db, LeavePolicy, policy_id, "Policy not found.", with_for_update=True)
    if is_live(await go_live(db)) and p.effective_from <= today_local():
        raise AppError(
            409, "policy_used", "This policy already applies: add a new one from a later day instead."
        )
    audit_service.record(
        db,
        actor=actor,
        action="leave.policy_removed",
        entity_type="leave_policy",
        entity_id=p.id,
        before=policy_out(p),
    )
    await db.delete(p)
    await db.commit()
