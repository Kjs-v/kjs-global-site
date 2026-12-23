"""Leave balances: my own (any staff member the `leave` area is on for), and HR's side by permission.

HR's routes work as soon as the area isn't off: HR sets the types, policies and go-live date while staff still see
nothing (leave = admin)."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.errors import AppError
from app.core.modules import area, running
from app.core.permissions import effective_permissions
from app.models.user import User
from app.services.leave import changes, ledger, policies, usage
from app.services.leave.common import check_dates

router = APIRouter()
Days = Annotated[Decimal, Field(ge=0, le=999, max_digits=6, decimal_places=2)]
HR = {"leave.approve_hr", "leave.manage", "leave.adjust"}


async def area_on(user: User = Depends(current_user)) -> User:
    if not running("leave"):
        raise AppError(404, "module_off", "This part of the portal isn't available yet.", {"module": "leave"})
    return user


area_on.module = "leave"  # read by the route map test
SET_UP = [Depends(area_on), Depends(require_permission("leave.manage"))]


async def any_hr(user: User = Depends(area_on)) -> User:
    if not HR & effective_permissions(user):
        raise AppError(403, "forbidden", "You don't have permission to do this.", {"needs": "leave.manage"})
    return user


# ---------- Mine ----------
@router.get("/balance", dependencies=area("leave"))
async def my_balance(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return {"go_live": await policies.go_live(db), "balances": await ledger.balances(db, user.id)}


@router.get("/ledger", dependencies=area("leave"))
async def my_ledger(
    page: int = Query(1, ge=1, le=10_000),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ledger.history(db, user.id, page)


@router.get("/check", dependencies=area("leave"))
async def check(
    leave_type: str,
    start_date: date,
    end_date: date,
    half: bool = False,
    replaces: int | None = None,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Before it is sent: how many days, and how many the balance does not cover (HR then decides about those)."""
    check_dates(start_date, end_date)
    old = await changes.own(db, user, replaces) if replaces else None
    return await usage.check(db, user, leave_type, start_date, end_date, half, old)


# ---------- HR: one person ----------
@router.get("/people/{user_id}/balance")
async def balance_of(user_id: int, _: User = Depends(any_hr), db: AsyncSession = Depends(get_db)):
    return {"go_live": await policies.go_live(db), "balances": await ledger.balances(db, user_id)}


@router.get("/people/{user_id}/ledger")
async def ledger_of(
    user_id: int,
    page: int = Query(1, ge=1, le=10_000),
    _: User = Depends(any_hr),
    db: AsyncSession = Depends(get_db),
):
    return await ledger.history(db, user_id, page)


class AdjustIn(BaseModel):
    type_id: int
    add: bool  # true = give days, false = take days
    days: Decimal = Field(max_digits=6, decimal_places=2)
    effective_on: date
    expires_on: date | None = None
    reason: str = Field(min_length=3, max_length=300)
    key: str = Field(pattern=r"^[A-Za-z0-9-]{8,60}$")  # made once per form: a double click counts once

    @field_validator("reason", mode="before")
    @classmethod
    def trim(cls, v):
        return v.strip() if isinstance(v, str) else v


@router.post("/people/{user_id}/adjust", dependencies=[Depends(area_on)])
async def adjust(
    user_id: int,
    data: AdjustIn,
    user: User = Depends(require_permission("leave.adjust")),
    db: AsyncSession = Depends(get_db),
):
    return await ledger.adjust(db, user, user_id=user_id, **data.model_dump())


# ---------- HR: go-live, types, policies ----------
@router.get("/settings")
async def settings(_: User = Depends(any_hr), db: AsyncSession = Depends(get_db)):
    day = await policies.go_live(db)
    return {"go_live": day, "live": policies.is_live(day)}


class GoLiveIn(BaseModel):
    go_live: date


@router.put("/settings", dependencies=SET_UP)
async def set_go_live(data: GoLiveIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return {"go_live": await policies.set_go_live(db, user, data.go_live)}


class TypeEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")  # the code can't be sent: it never changes

    name: str = Field(None, min_length=2, max_length=60)
    paid: bool = None
    half_day: bool = None
    needs_document: bool = None
    archived: bool = None
    departments: list[str] = Field(None, max_length=50)
    min_service_months: int = Field(None, ge=0, le=600)
    sort_order: int = Field(None, ge=0, le=1000)


class TypeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^[a-z][a-z0-9_]{1,29}$")
    name: str = Field(min_length=2, max_length=60)
    paid: bool
    half_day: bool = True
    needs_document: bool = False
    archived: bool = False
    departments: list[str] = Field(default=[], max_length=50)
    min_service_months: int = Field(0, ge=0, le=600)
    sort_order: int = Field(100, ge=0, le=1000)


@router.get("/types")
async def types(_: User = Depends(any_hr), db: AsyncSession = Depends(get_db)):
    return await policies.list_types(db)


@router.post("/types", status_code=201, dependencies=SET_UP)
async def add_type(data: TypeIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await policies.add_type(db, user, data.code, data.model_dump(exclude={"code"}))


@router.patch("/types/{type_id}", dependencies=SET_UP)
async def edit_type(
    type_id: int, data: TypeEdit, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await policies.edit_type(db, user, type_id, data.model_dump(exclude_unset=True))


class PolicyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_from: date
    entitlement: Days | None = None  # days a year; "days" works it out
    cycle_start_month: int = Field(ge=1, le=12)
    credit_every: Literal["monthly", "quarterly", "half_yearly", "yearly", "custom", "days"]
    credit_months: list[int] = Field(default=[], max_length=12)
    every_days: int | None = Field(None, ge=1, le=365)
    credit_days: Days | None = None
    timing: Literal["upfront", "accrued"]
    prorate: bool = True
    unused: Literal["carry", "expire", "encash", "mix"]
    carry_limit: Days | None = None
    carry_expires_months: int | None = Field(None, ge=1, le=60)
    encash_limit: Days | None = None
    allow_advance: bool = False
    pay_next_year: bool = True

    @model_validator(mode="after")
    def fits(self):
        if self.credit_every == "days":
            if not self.every_days or not self.credit_days or self.entitlement is not None:
                raise ValueError("Say how many days are given, and for every how many days.")
            self.entitlement = self.credit_days * (365 // self.every_days)
            if self.entitlement > 999:
                raise ValueError("That is more than 999 days a year.")
        elif self.entitlement is None or self.every_days is not None or self.credit_days is not None:
            raise ValueError("Say how many days a year are given.")
        months = self.credit_months
        if self.credit_every == "custom":
            if not months or len(set(months)) != len(months) or not all(1 <= m <= 12 for m in months):
                raise ValueError("Pick the months (1 to 12, each once) for custom credits.")
            self.credit_months = sorted(months)
        elif months:
            raise ValueError("Months are for custom credits only.")
        carries = self.unused in ("carry", "mix")
        if not carries and (self.carry_limit is not None or self.carry_expires_months is not None):
            raise ValueError("A carry-forward limit or end is only for days that are carried forward.")
        if self.unused == "mix" and self.carry_limit is None:
            raise ValueError("Say how many days are carried on at most: the ones above it are encashed.")
        if self.unused not in ("encash", "mix") and self.encash_limit is not None:
            raise ValueError("A limit on encashing is only for days that are encashed.")
        if carries and not self.pay_next_year:
            raise ValueError("Days that are carried on belong to the next year too.")
        return self


@router.get("/types/{type_id}/policies")
async def list_policies(type_id: int, _: User = Depends(any_hr), db: AsyncSession = Depends(get_db)):
    return await policies.list_policies(db, type_id)


@router.post("/types/{type_id}/policies", status_code=201, dependencies=SET_UP)
async def add_policy(
    type_id: int, data: PolicyIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await policies.add_policy(db, user, type_id, data.model_dump())


@router.delete("/policies/{policy_id}", status_code=204, dependencies=SET_UP)
async def remove_policy(
    policy_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    await policies.remove_policy(db, user, policy_id)
