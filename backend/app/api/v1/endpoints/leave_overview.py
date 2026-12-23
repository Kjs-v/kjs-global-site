"""Leave for HR: everyone's balances, the leave calendar and the report. Any one of the three leave permissions; the
report as a file needs `attendance.download` too."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.leave import any_hr
from app.core.database import get_db
from app.core.deps import require_permission
from app.core.errors import AppError
from app.services.leave import overview, report

router = APIRouter(dependencies=[Depends(any_hr)])


@router.get("/people")
async def people(db: AsyncSession = Depends(get_db)):
    return {"departments": await overview.departments(db), "people": await overview.people(db)}


@router.get("/calendar")
async def calendar(
    start: date,
    end: date,
    department: str = Query("", max_length=80),
    leave_type: str = Query("", max_length=30),
    waiting: bool = True,
    db: AsyncSession = Depends(get_db),
):
    if not 0 <= (end - start).days <= 366:
        raise AppError(422, "bad_dates", "Pick an end date after the start date, at most a year later.")
    return await overview.calendar(db, start, end, department, leave_type, waiting)


async def filters(
    start: date,
    end: date,
    user_id: int | None = Query(None, ge=1, le=2_000_000_000),
    department: str = Query("", max_length=80),
    manager_id: int | None = Query(None, ge=1, le=2_000_000_000),
    leave_type: str = Query("", max_length=30),
    status: Literal["", "pending", "approved", "rejected", "cancelled"] = "",
) -> report.Filters:
    return report.Filters(start, end, user_id, department, manager_id, leave_type, status)


@router.get("/report")
async def leave_report(f: report.Filters = Depends(filters), db: AsyncSession = Depends(get_db)):
    return await report.report(db, f)


@router.get("/report.xlsx", dependencies=[Depends(require_permission("attendance.download"))])
async def leave_report_file(f: report.Filters = Depends(filters), db: AsyncSession = Depends(get_db)):
    return StreamingResponse(
        await report.excel(db, f),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="KJS_Leave_{f.start}_{f.end}.xlsx"',
            "Cache-Control": "no-store",
        },
    )
