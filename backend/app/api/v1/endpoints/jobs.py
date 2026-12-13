"""Settings > Background jobs (plan B). Everything needs `jobs.manage` (given person by person; protected)."""

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission
from app.models.user import User
from app.services import jobs_service

router = APIRouter()
manager = require_permission("jobs.manage")
NAME = Path(pattern=r"^[a-z0-9_]{1,60}$")


class SwitchIn(BaseModel):
    enabled: bool


@router.get("/jobs")
async def jobs(_: User = Depends(manager), db: AsyncSession = Depends(get_db)):
    return await jobs_service.list_jobs(db)


@router.put("/jobs/{name}")
async def switch(data: SwitchIn, name: str = NAME, user: User = Depends(manager), db: AsyncSession = Depends(get_db)):
    return await jobs_service.set_enabled(db, user, name, data.enabled)


@router.post("/jobs/{name}/run", status_code=202)
async def run(name: str = NAME, user: User = Depends(manager), db: AsyncSession = Depends(get_db)):
    return await jobs_service.run_now(db, user, name)
