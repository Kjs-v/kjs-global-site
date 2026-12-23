"""Error alerts: a short email and bell when the backend logs an error (core/error_watch.py counts them).

To everyone holding jobs.manage. One alert lists every new error; the same error is told again only after
notifications.ini error_repeat_minutes, with how often it happened since. What the alert never has: the error's own
text (the server log has it, by request ID: docs/debugging.md 6).
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import tz
from app.core.config.ini import cfg
from app.core.error_watch import JOB, Group, watch
from app.jobs.runner import job
from app.services import notification_service

LINES = 10  # errors listed in one alert; the rest are counted


def _line(g: Group) -> str:
    what = ", ".join(p for p in (g.event, g.error, g.place, g.job and f"job {g.job}") if p)
    times = "1 time" if g.count == 1 else f"{g.count} times"
    request = f", request {g.request_id}" if g.request_id else ""
    return f"{what}: {times}, last {g.last_at.astimezone(tz()):%d %b %H:%M}{request}"


def alert_text(groups: list[Group]) -> tuple[str, str]:
    groups = sorted(groups, key=lambda g: g.count, reverse=True)
    title = "1 error on the site" if len(groups) == 1 else f"{len(groups)} different errors on the site"
    lines = [f"{i}. {_line(g)}" for i, g in enumerate(groups[:LINES], 1)]
    if len(groups) > LINES:
        lines.append(f"and {len(groups) - LINES} more")
    lines.append("\nThe details are in the backend log: search it for the request ID or the name above.")
    return title, "\n".join(lines)


@job(JOB, any_time=True)
async def error_alerts(db: AsyncSession) -> dict:
    """Email and bell when the backend has an error. The same error is told again only after a wait."""
    if not watch.waiting:
        return {"errors": 0}
    people = await notification_service.users_with(db, "jobs.manage")
    if not people:
        return {"errors": 0, "people": 0}  # they keep counting until somebody can be told
    groups = watch.take(cfg().notifications.error_repeat_minutes)
    if not groups:
        return {"errors": 0}
    try:
        title, body = alert_text(groups)
        notification_service.notify(db, people, "system.errors", title, body)
        await db.commit()
    except BaseException:  # also cancelled at shutdown or over time
        watch.put_back(groups)
        raise
    return {"errors": len(groups), "people": len(people)}
