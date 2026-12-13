"""Settings > Background jobs (plan B): see every job, switch one on or off, run one now. Needs `jobs.manage`.

- Off here = the loop skips it (job_settings.enabled). app.ini `jobs_enabled` stays the master switch for all.
- Run now: in the background (the page doesn't wait), still refused while the master switch is off, the job's
  portal area is off (config/modules.ini) or the job itself is switched off here. Outside job hours it runs anyway: that is what the button is for.
- Every switch and every Run now goes in the audit log."""

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.modules import level
from app.jobs import runner
from app.models.job_setting import JobSetting
from app.models.user import User
from app.services import audit_service

log = logging.getLogger(__name__)
_running: dict[str, asyncio.Task] = {}  # job name -> its Run now task (one at a time per job; keeps it alive)


async def stop_running() -> None:
    """At shutdown: stop the Run now tasks still going (each saves "cancelled") before the database closes."""
    tasks = [t for t in _running.values() if isinstance(t, asyncio.Task) and not t.done()]
    for t in tasks:
        t.cancel()
    for t in tasks:
        try:
            await t
        except BaseException:  # cancelled, or it failed: nothing more to do at shutdown
            pass


def _about(name: str) -> str:
    doc = (runner.JOBS[name].__doc__ or "").strip()
    return doc.split("\n\n")[0].replace("\n", " ").strip()[:300]


def _check(name: str) -> None:
    if name not in runner.JOBS:
        raise AppError(404, "not_found", "No background job by that name.")


async def list_jobs(db: AsyncSession) -> dict:
    rows = {r.name: r for r in (await db.scalars(select(JobSetting))).all()}
    jobs = []
    for name in sorted(runner.JOBS):
        r, area = rows.get(name), runner.JOB_MODULE.get(name)
        jobs.append(
            {
                "name": name,
                "about": _about(name),
                "area": area,
                "area_level": level(area) if area else None,  # on | admin | off
                "any_time": name in runner.ANY_TIME,
                "enabled": r.enabled if r else True,
                "last_started_at": r.last_started_at if r else None,
                "last_finished_at": r.last_finished_at if r else None,
                "last_status": r.last_status if r else "",
                "last_result": r.last_result if r else None,
                "last_error": r.last_error if r else "",
                "last_manual": r.last_manual if r else False,
                "saved_at": r.updated_at if r else None,  # moves with every saved run or skipped click
                # A Run now started here is still going (the page waits for this to turn false)
                "manual_running": name in _running and not _running[name].done(),
            }
        )
    c = cfg().app
    return {
        "jobs_enabled": c.jobs_enabled,
        "in_job_hours": runner.in_job_hours(),
        "jobs_hours": c.jobs_hours,
        "interval_seconds": c.jobs_interval_seconds,
        "job_timeout_seconds": c.job_timeout_seconds,  # the page waits this long for a Run now result
        "jobs": jobs,
    }


async def set_enabled(db: AsyncSession, actor: User, name: str, enabled: bool) -> dict:
    _check(name)
    # Make sure the row exists without a race (the loop may save a run of it right now), then lock it
    await db.execute(insert(JobSetting).values(name=name).on_conflict_do_nothing(index_elements=["name"]))
    row = await db.get(JobSetting, name, with_for_update=True, populate_existing=True)
    before = row.enabled
    row.enabled, row.updated_by = enabled, actor.id
    if before != enabled:
        audit_service.record(
            db,
            actor=actor,
            action="job.switched",
            entity_type="job",
            entity_id=name,
            before={"enabled": before},
            after={"enabled": enabled},
        )
    await db.commit()
    return {"name": name, "enabled": enabled}


async def run_now(db: AsyncSession, actor: User, name: str) -> dict:
    _check(name)
    if not cfg().app.jobs_enabled:
        raise AppError(409, "jobs_off", "Background jobs are switched off for the whole server (app.ini).")
    area = runner.JOB_MODULE.get(name)
    if area and level(area) == "off":
        raise AppError(409, "module_off", f"This job's area ({area}) is switched off.")
    row = await db.get(JobSetting, name)
    if row is not None and not row.enabled:
        raise AppError(409, "job_off", "This job is switched off here. Switch it on first.")
    if name in _running and not _running[name].done():
        raise AppError(409, "already_running", "A Run now of this job is still going. Wait for it to finish.")
    # Taken before any await: a double click can't slip in while the audit row is saved
    placeholder = asyncio.get_running_loop().create_future()
    _running[name] = placeholder
    try:
        audit_service.record(db, actor=actor, action="job.run_now", entity_type="job", entity_id=name)
        await db.commit()
    except BaseException:
        _running.pop(name, None)
        raise
    if settings.APP_ENV == "test":
        try:
            await runner.run_job(name, manual=True)  # tests: the result is there when the call returns
        finally:
            _running.pop(name, None)
    else:
        task = asyncio.create_task(runner.run_job(name, manual=True))
        _running[name] = task
        task.add_done_callback(lambda t, n=name: _running.pop(n, None) if _running.get(n) is t else None)
    return {"name": name, "started": True}
