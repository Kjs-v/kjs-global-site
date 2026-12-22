"""Leave for HR: everyone's balances and the leave calendar. Any one of the three leave permissions."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.leave import any_hr
from app.core.database import get_db
from app.core.errors import AppError
from app.services.leave import overview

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
