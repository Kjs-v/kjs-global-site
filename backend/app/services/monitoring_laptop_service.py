"""Employee Monitoring, Laptops and alerts: the laptops, adding and removing one, and marking an alert done.

Managers see the laptops of the people who report to them. Changing anything is for admins, and the monitoring server asks
for their linked owner / HR / IT account too. Every change is in the activity log, written BEFORE it is sent (its answer can
be lost after it was done).
"""
import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.monitoring_link import AttendanceEvent
from app.models.user import User
from app.services import audit_service
from app.services import monitoring_service as svc

log = logging.getLogger(__name__)


async def laptops(db: AsyncSession, user: User) -> dict:
    allowed = await svc.team(db, user)
    last_event = await db.scalar(select(func.max(AttendanceEvent.created_at)))
    await svc._let_go(db)
    out = {"link": "ok", "may_change": user.role == "admin", "last_attendance_at": last_event, "screenshot_interval_min": None, "laptops": []}
    try:
        data = await svc.call("GET", "/api/crm/devices")
        out["laptops"] = svc._mine(data["devices"], allowed)
        out["screenshot_interval_min"] = data.get("screenshot_interval_min")
    except AppError as e:
        out["link"] = "not_set_up" if e.code == "monitoring_not_set_up" else "down"
    except (ValueError, TypeError, KeyError, AttributeError):  # an answer that is not ours (a proxy's page)
        log.warning("monitoring.bad_answer", extra={"path": "/api/crm/devices"})
        out["link"] = "down"
    return out


async def _change(db: AsyncSession, user: User, action: str, entity: str, entity_id: int, path: str, body: dict | None = None) -> dict:
    if user.role != "admin":
        raise AppError(403, "forbidden", "Only an admin can change this.")
    audit_service.record(db, actor=user, action=action, entity_type=entity, entity_id=entity_id)
    await db.commit()
    try:
        return await svc.call("POST", path, body=body, actor=user)
    except AppError as e:
        if e.code == "monitoring_forbidden":
            raise AppError(403, "not_linked", "Your admin account is not linked to a monitoring account yet.") from e
        raise


async def remove(db: AsyncSession, user: User, laptop_id: int) -> dict:
    return await _change(db, user, "monitoring.laptop_removed", "laptop", laptop_id, f"/api/crm/devices/{laptop_id}/revoke")


async def alert_done(db: AsyncSession, user: User, alert_id: int) -> dict:
    return await _change(db, user, "monitoring.alert_done", "monitoring_alert", alert_id, f"/api/crm/alerts/{alert_id}/resolve", {"note": None})


async def add(db: AsyncSession, user: User, person_id: int) -> dict:
    """The one-time install command for this person's laptop. It is shown once and never kept here."""
    person = await db.get(User, person_id)
    if person is None or person.status != "active":
        raise AppError(404, "not_found", "No such active employee.")
    try:
        return await _change(db, user, "monitoring.laptop_added", "user", person.id, "/api/crm/enroll-tokens",
                             {"crm_employee_id": str(person.id)})
    except AppError as e:
        if e.code == "monitoring_not_found":
            raise AppError(409, "not_known_yet", "The monitoring server does not know this person yet. Try again in a few minutes.") from e
        raise
