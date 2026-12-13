"""Auto-assign. Settings, import, preview, run now: `assign.manage`. Own batches: any staff."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.errors import AppError
from app.models.user import User
from app.services import assign_service
from app.services.assign import pool, record_import

router = APIRouter()


@router.get("/overview")
async def overview(
    _: User = Depends(require_permission("assign.manage")), db: AsyncSession = Depends(get_db)
):
    return await assign_service.overview(db)


@router.post("/import", status_code=201)
async def import_records(
    file: UploadFile = File(...),
    default_category: str = Form(""),
    user: User = Depends(require_permission("assign.manage")),
    db: AsyncSession = Depends(get_db),
):
    max_mb = cfg().assign.import_max_mb  # config/assign.ini
    data = await file.read(max_mb * 1024 * 1024 + 1)
    if len(data) > max_mb * 1024 * 1024:
        raise AppError(413, "too_big", f"Max {max_mb} MB per import.")
    return await record_import.import_records(db, user, file.filename or "import", data, default_category)


class OneRunPerson(BaseModel):
    user_id: int = Field(ge=1, le=2**31 - 1)
    categories: list[str] = Field(min_length=1, max_length=20)
    size: int = Field(ge=1, le=500)  # how many for this person, this run (assign.ini batch_size's own bound)
    added: bool = False  # added for this run by the admin (no checked-in / receiving-tasks check)


class OneRunIn(BaseModel):
    """Changes for ONE run (plan E): who runs, with which categories and how many. Never saved."""

    people: list[OneRunPerson] = Field(max_length=200)


@router.get("/preview")
async def preview(_: User = Depends(require_permission("assign.manage")), db: AsyncSession = Depends(get_db)):
    return await pool.preview(db)


@router.post("/preview")
async def preview_one_run(
    data: OneRunIn, _: User = Depends(require_permission("assign.manage")), db: AsyncSession = Depends(get_db)
):
    return await pool.preview(db, one_run=[p.model_dump() for p in data.people])


@router.post("/run")
async def run_now(
    data: OneRunIn | None = None,
    user: User = Depends(require_permission("assign.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Run now; with a body, the changes apply to this run only (the saved list stays as it is)."""
    return await pool.run(db, user, one_run=[p.model_dump() for p in data.people] if data else None)


class CategoriesIn(BaseModel):
    categories: list[str] = Field(max_length=20)


@router.post("/staff/{user_id}/categories", status_code=204)
async def set_categories(
    user_id: int,
    data: CategoriesIn,
    user: User = Depends(require_permission("assign.manage")),
    db: AsyncSession = Depends(get_db),
):
    await assign_service.set_categories(db, user, user_id, data.categories)


# ---------- My batches ----------
@router.get("/my-batches")
async def my_batches(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await assign_service.my_batches(db, user)


class RecordIn(BaseModel):
    status: Literal["assigned", "done", "skipped"]
    outcome: str = Field(default="", max_length=300)  # the note
    result: str | None = Field(default=None, max_length=40)  # from the outcome list (None = leave as it is)
    call_back_on: date | None = None  # needed with result "call_back": the day to call again


@router.patch("/records/{record_id}")
async def update_record(
    record_id: int, data: RecordIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    return await assign_service.update_record(
        db, user, record_id, data.status, data.outcome, data.result, data.call_back_on
    )


@router.post("/records/{record_id}/make-lead", status_code=201)
async def make_lead(
    record_id: int, user: User = Depends(require_permission("leads.view")), db: AsyncSession = Depends(get_db)
):
    """A worked record becomes an internal lead of the person who worked it."""
    return await assign_service.make_lead(db, user, record_id)


@router.get("/my-call-backs")
async def my_call_backs(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await assign_service.my_call_backs(db, user)
