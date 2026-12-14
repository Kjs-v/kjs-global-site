"""Settings > Background jobs (plan B). Everything needs `jobs.manage` (given person by person; protected)."""

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_permission
from app.models.user import User
from app.services import config_override_service, jobs_service

router = APIRouter()
manager = require_permission("jobs.manage")
NAME = Path(pattern=r"^[a-z0-9_]{1,60}$")
SETTING = Path(pattern=r"^[a-z_]{1,40}\.[a-z0-9_]{1,60}$")


class SwitchIn(BaseModel):
    enabled: bool


@router.get("/jobs")
async def jobs(_: User = Depends(manager), db: AsyncSession = Depends(get_db)):
    return await jobs_service.list_jobs(db)


@router.put("/jobs/{name}")
async def switch(
    data: SwitchIn, name: str = NAME, user: User = Depends(manager), db: AsyncSession = Depends(get_db)
):
    return await jobs_service.set_enabled(db, user, name, data.enabled)


@router.post("/jobs/{name}/run", status_code=202)
async def run(name: str = NAME, user: User = Depends(manager), db: AsyncSession = Depends(get_db)):
    return await jobs_service.run_now(db, user, name)


class SettingIn(BaseModel):
    value: str = Field(min_length=1, max_length=200)  # as written in the ini file ("15", "09:30")


@router.get("/jobs/{name}/settings")
async def settings(name: str = NAME, _: User = Depends(manager), db: AsyncSession = Depends(get_db)):
    return await config_override_service.list_for_job(db, name)


@router.put("/jobs/{name}/settings/{setting}")
async def set_setting(
    data: SettingIn,
    name: str = NAME,
    setting: str = SETTING,
    user: User = Depends(manager),
    db: AsyncSession = Depends(get_db),
):
    return await config_override_service.set_value(db, user, name, setting, data.value)


@router.delete("/jobs/{name}/settings/{setting}")
async def reset_setting(
    name: str = NAME,
    setting: str = SETTING,
    user: User = Depends(manager),
    db: AsyncSession = Depends(get_db),
):
    return await config_override_service.reset(db, user, name, setting)
