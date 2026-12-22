"""The team attendance report: on screen with `attendance.manage`, as Excel with `attendance.download` too."""

import urllib.parse
from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission
from app.models.user import User
from app.services.attendance import export as attendance_export
from app.services.attendance import report as attendance_report

router = APIRouter()


@router.get("/report")
async def report_attendance(
    start_date: date = Query(...),
    end_date: date = Query(...),
    user_id: int | None = Query(None),
    status: str | None = Query(None),
    page: int = Query(1, ge=1),
    _: User = Depends(require_permission("attendance.manage")),
    db: AsyncSession = Depends(get_db),
):
    """The team report on screen: the same rows and totals as the Excel."""
    return await attendance_report.preview(db, start_date, end_date, user_id, status, page)


@router.get("/export")
async def export_attendance(
    start_date: date = Query(...),
    end_date: date = Query(...),
    user_id: int | None = Query(None),
    status: str | None = Query(None),
    _: User = Depends(require_permission("attendance.manage")),
    __: User = Depends(require_permission("attendance.download")),
    db: AsyncSession = Depends(get_db),
):
    stream = await attendance_export.export_excel(
        db, start_date, end_date, user_id=user_id, status_filter=status
    )
    filename = f"KJS_Attendance_{start_date}_{end_date}.xlsx"
    encoded_filename = urllib.parse.quote(filename)
    headers = {
        "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{encoded_filename}",
        "Cache-Control": "no-cache",
    }
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )
