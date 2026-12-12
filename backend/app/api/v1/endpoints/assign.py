"""Auto-assign. Settings, import, preview, run now: `assign.manage`. Own batches: any staff."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.errors import AppError
from app.models.user import User
from app.core.permissions import effective_permissions
from app.services import assign_service, audit_service, record_export_service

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
    return await assign_service.import_records(db, user, file.filename or "import", data, default_category)


@router.get("/preview")
async def preview(_: User = Depends(require_permission("assign.manage")), db: AsyncSession = Depends(get_db)):
    return await assign_service.preview(db)


@router.post("/run")
async def run_now(
    user: User = Depends(require_permission("assign.manage")), db: AsyncSession = Depends(get_db)
):
    return await assign_service.run(db, user)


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


@router.get("/records/export")
async def export_records(
    result: str | None = Query(None, max_length=40),  # "" = no result yet
    status: str | None = Query(None, max_length=20),
    category: str | None = Query(None, max_length=60),
    user_id: int | None = Query(None),
    list_id: int | None = Query(None),
    done_from: date | None = Query(None),
    done_to: date | None = Query(None),
    user: User = Depends(require_permission("assign.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Excel of the records matching the filters. Buyer contacts leave the portal: needs leads.download too
    (a protected permission), like every download of leads."""
    if "leads.download" not in effective_permissions(user):
        raise AppError(403, "forbidden", "You don't have permission to do this.", {"needs": "leads.download"})
    data = await record_export_service.excel(
        db, result=result, status=status, category=category, user_id=user_id, list_id=list_id,
        done_from=done_from, done_to=done_to,
    )
    audit_service.record(
        db, actor=user, action="records.exported", entity_type="buyer_record",
        after={"result": result, "status": status, "category": category, "user_id": user_id, "list_id": list_id,
               "done_from": str(done_from or ""), "done_to": str(done_to or "")},
    )
    await db.commit()
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="KJS_records.xlsx"', "Cache-Control": "no-store"},
    )


@router.get("/my-call-backs")
async def my_call_backs(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await assign_service.my_call_backs(db, user)
