"""Employee Monitoring pages (/api/v1/monitoring): live status, unlock approvals, alerts, day reports and the
live stream. Rules and who-sees-whom: services/monitoring_service.py."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.deps import current_user, require_permission, session_user
from app.core.errors import AppError
from app.core.modules import require_visible
from app.models.user import User
from app.services import monitoring_laptop_service as laptop_svc
from app.services import monitoring_person_service as person_svc
from app.services import monitoring_report_service as report_svc
from app.services import monitoring_service as svc
from app.services import monitoring_team_service as team_svc

router = APIRouter()  # mounted with area("monitoring")
stream_router = APIRouter()  # no area dependency: that would hold a DB session for the whole stream


class DecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str | None = Field(default=None, max_length=1000)


def _any_monitoring(user: User) -> None:
    if not svc.perms(user) & {svc.VIEW, svc.APPROVE}:
        raise AppError(403, "forbidden", "You don't have permission to do this.", {"needs": svc.VIEW})


@router.get("/live")
async def live(user: User = Depends(require_permission(svc.VIEW)), db: AsyncSession = Depends(get_db)):
    return await svc.live(db, user)


@router.get("/team")
async def team(
    day: date | None = Query(default=None, alias="date"),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """Team today: everyone this person may see, for one day."""
    return await team_svc.team(db, user, day or today_local())


PersonId = Path(ge=1, le=2_147_483_647)


@router.get("/people")
async def people(user: User = Depends(require_permission(svc.VIEW)), db: AsyncSession = Depends(get_db)):
    return await person_svc.people(db, user)


@router.get("/people/{user_id}")
async def person(
    user_id: int = PersonId,
    day: date | None = Query(default=None, alias="date"),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """One employee: everything about one day."""
    return await person_svc.person(db, user, user_id, day or today_local())


@router.get("/people/{user_id}/screenshots")
async def screenshots(
    user_id: int = PersonId,
    day: date | None = Query(default=None, alias="date"),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    return await person_svc.screenshots(db, user, user_id, day or today_local())


@router.get("/people/{user_id}/open-items")
async def open_items(
    response: Response,
    user_id: int = PersonId,
    day: date | None = Query(default=None, alias="date"),
    kind: Literal["window", "tab", "program"] | None = None,
    q: str | None = Query(default=None, max_length=200),
    system: bool = False,
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """Everything that was open on the laptop that day. Admins only."""
    response.headers["Cache-Control"] = "private, no-store"
    return await person_svc.open_items(db, user, user_id, day or today_local(), kind, q, system)


@router.get("/people/{user_id}/screenshots/{shot}/{kind}")
async def screenshot(
    shot: str,
    kind: str,
    user_id: int = PersonId,
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    data = await person_svc.screenshot(db, user, user_id, shot, kind)
    return Response(
        data,
        media_type="image/webp",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


class LaptopIn(BaseModel):
    user_id: int = Field(ge=1, le=2_147_483_647)
    # How long the install link works. None = never expires. The monitoring server checks the same bounds.
    valid_hours: int | None = Field(default=72, ge=1, le=24 * 365 * 10)


@router.get("/laptops")
async def laptops(user: User = Depends(require_permission(svc.VIEW)), db: AsyncSession = Depends(get_db)):
    return await laptop_svc.laptops(db, user)


@router.post("/laptops")
async def add_laptop(
    data: LaptopIn,
    response: Response,
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """A one-time install command for this person's laptop. Admins only."""
    response.headers["Cache-Control"] = "private, no-store"
    return await laptop_svc.add(db, user, data.user_id, data.valid_hours)


@router.get("/laptop-links")
async def laptop_links(
    user: User = Depends(require_permission(svc.VIEW)), db: AsyncSession = Depends(get_db)
):
    """Install links not used yet. Admins only."""
    return await laptop_svc.open_links(db, user)


@router.post("/laptop-links/{link_id}/cancel")
async def cancel_laptop_link(
    link_id: int = Path(ge=1, le=2**53),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    return await laptop_svc.cancel_link(db, user, link_id)


@router.post("/laptops/{laptop_id}/remove")
async def remove_laptop(
    laptop_id: int = Path(ge=1, le=2_147_483_647),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    return await laptop_svc.remove(db, user, laptop_id)


@router.post("/laptops/{laptop_id}/restore")
async def restore_laptop(
    laptop_id: int = Path(ge=1, le=2_147_483_647),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """Admins only."""
    return await laptop_svc.restore(db, user, laptop_id)


class LockIn(BaseModel):
    message: str | None = Field(default=None, max_length=300)  # shown on the lock screen


@router.post("/laptops/{laptop_id}/lock")
async def lock_laptop(
    data: LockIn,
    laptop_id: int = Path(ge=1, le=2_147_483_647),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """Admins only."""
    return await laptop_svc.lock(db, user, laptop_id, data.message)


@router.post("/laptops/{laptop_id}/unlock")
async def unlock_laptop(
    laptop_id: int = Path(ge=1, le=2_147_483_647),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """Admins only."""
    return await laptop_svc.unlock(db, user, laptop_id)


@router.post("/alerts/{alert_id}/done")
async def alert_done(
    alert_id: int = Path(ge=1, le=2**53),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    return await laptop_svc.alert_done(db, user, alert_id)


@router.get("/alerts")
async def alerts(
    open_only: bool = True,
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    return await svc.alerts(db, user, open_only)


@router.get("/summary")
async def summary(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Numbers for the menu badge."""
    _any_monitoring(user)
    return await svc.summary(db, user)


@router.get("/unlock-requests")
async def unlock_requests(
    status: Literal["pending", "approved", "rejected", "all"] = "pending",
    user: User = Depends(require_permission(svc.APPROVE)),
    db: AsyncSession = Depends(get_db),
):
    return await svc.unlock_requests(db, user, status)


@router.post("/unlock-requests/{request_id}/decision")
async def decide(
    request_id: int,
    data: DecisionIn,
    user: User = Depends(require_permission(svc.APPROVE)),
    db: AsyncSession = Depends(get_db),
):
    return await svc.decide(db, user, request_id, data.decision, data.comment)


@router.get("/reports/team")
async def team_report(
    start: date = Query(alias="from"),
    end: date = Query(alias="to"),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """Reports: everyone's totals for a range."""
    return await report_svc.report(db, user, start, end)


@router.get("/reports/team.xlsx")
async def team_report_excel(
    start: date = Query(alias="from"),
    end: date = Query(alias="to"),
    department: str | None = Query(default=None, max_length=200),
    user: User = Depends(require_permission(svc.VIEW)),
    db: AsyncSession = Depends(get_db),
):
    data = await report_svc.excel(db, user, start, end, department)
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="KJS_Monitoring_{start}_{end}.xlsx"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/reports/daily")
async def daily(
    employee_id: str = Query(max_length=20),
    day: date = Query(alias="date"),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await svc.daily(db, user, employee_id, day)


@router.get("/me/today")
async def my_day(
    day: date | None = Query(default=None, alias="date"),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.core.clock import today_local

    return await svc.daily(db, user, str(user.id), day or today_local())


async def _stream_user(request: Request) -> int:
    """The login check for the stream, with its OWN short database session: a stream stays open for many
    minutes, and get_db would hold a database connection for all of it."""
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not token:
        raise AppError(401, "not_logged_in", "Please log in.")
    async with AsyncSessionLocal() as db:
        user = await session_user(db, token)
        if user is None:
            raise AppError(401, "not_logged_in", "Your session has ended. Please log in again.")
        require_visible(user, "monitoring")  # inside the session: the login check may have saved the row
        _any_monitoring(user)
        user_id = user.id
    return user_id


_stream_user.module = "monitoring"  # the route map test: it checks the area itself


@stream_router.get("/stream")
async def live_stream(request: Request, _: int = Depends(_stream_user)):
    """Server-Sent Events: `changed` the moment the monitoring server pushes something (no data in it: the
    page reloads what this person may see). nginx passes it unbuffered (deploy/nginx/default.conf)."""
    return StreamingResponse(
        svc.stream(request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
