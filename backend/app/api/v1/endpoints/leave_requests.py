"""Leave requests: asking, changing, cancelling, and the two approvals. Under /attendance and its area: they work with
balances (the `leave` area) off. Who may decide is in the services: the employee's manager, then leave.approve_hr."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.errors import AppError
from app.models.user import User
from app.services import leave_service
from app.services.leave import approval, changes, documents, lists

router = APIRouter()
Days = Annotated[Decimal, Field(ge=0, le=366, max_digits=5, decimal_places=2)]


# ---------- Mine ----------
class LeaveRequestIn(BaseModel):
    leave_type: str = Field(min_length=2, max_length=30)
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=500)
    is_half_day: bool = False
    half_day_session: str | None = None


@router.post("/leaves", status_code=201)
async def create_leave(
    data: LeaveRequestIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await leave_service.request_leave(db, user, **data.model_dump())


@router.get("/leaves")
async def my_leaves(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await lists.mine(db, user)


@router.post("/leaves/{leave_id}/change", status_code=201)
async def change_leave(
    leave_id: int,
    data: LeaveRequestIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """New dates (or another type): a new request with its own approvals."""
    return await leave_service.request_leave(db, user, **data.model_dump(), replaces=leave_id)


@router.post("/leaves/{leave_id}/cancel")
async def cancel_leave(leave_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await changes.cancel(db, user, leave_id)


@router.get("/leave-types")
async def leave_types(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await leave_service.types_for(db, user)


# Reading them: /files?owner_type=leave&owner_id=<request> (documents.py decides who may)
@router.post("/leaves/{leave_id}/documents", status_code=201)
async def add_document(
    leave_id: int, file: UploadFile, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await documents.add(db, user, leave_id, file)


@router.delete("/leaves/{leave_id}/documents/{file_id}", status_code=204)
async def remove_document(
    leave_id: int, file_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    await documents.remove(db, user, leave_id, file_id)


# ---------- Deciding ----------
@router.get("/leaves/approvals")
async def pending_leaves(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """What waits for me: my people's requests (I am their manager), and HR's step with leave.approve_hr."""
    return await lists.for_approver(db, user)


class DecideLeaveIn(BaseModel):
    approve: bool
    rejection_reason: str | None = Field(None, max_length=255)
    step: Literal["manager", "hr"] | None = None  # the step the person saw
    # HR only: the days the balance does not cover (split.short), as unpaid and as an advance
    unpaid: Days | None = None
    advance: Days | None = None


@router.post("/leaves/approvals/{leave_id}")
async def decide_leave(
    leave_id: int, data: DecideLeaveIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    if data.step is None:  # a page or bot button from before two steps
        raise AppError(409, "old_page", "Leave now has two approvals. Load the page again to decide it.")
    return await approval.decide_leave(db, user, leave_id, **data.model_dump())


class ReassignIn(BaseModel):
    user_id: int
    reason: str = Field(min_length=3, max_length=300)


@router.post("/leaves/approvals/{leave_id}/reassign")
async def reassign_leave(
    leave_id: int,
    data: ReassignIn,
    user: User = Depends(require_permission("leave.approve_hr")),
    db: AsyncSession = Depends(get_db),
):
    return await approval.reassign(db, user, leave_id, data.user_id, data.reason.strip())


class CancelIn(BaseModel):
    approve: bool  # true = the approved leave is cancelled
    reason: str = Field(min_length=3, max_length=300)


@router.post("/leaves/approvals/{leave_id}/cancel")
async def decide_cancel(
    leave_id: int,
    data: CancelIn,
    user: User = Depends(require_permission("leave.approve_hr")),
    db: AsyncSession = Depends(get_db),
):
    return await changes.decide_cancel(db, user, leave_id, data.approve, data.reason.strip())
