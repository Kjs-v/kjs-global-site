"""Background jobs: a small loop inside the API process.

Every `jobs_interval_seconds` (config/app.ini), during `jobs_hours` on working days,
it runs each registered job once. Each job:
- gets its own DB session and a short job_run_id that appears on its log lines;
- runs under a Postgres advisory lock, so if we ever start two API processes the job
  doesn't start twice at once. The lock ends at the job's first commit(), so a job that commits as it
  goes (send_emails) must also be safe on its own (it is: SKIP LOCKED) (CR24.iv);
- must be safe to run again (idempotent): it checks what's already done before acting.

Add a job:  @job("send_emails")  async def send_emails(db): ...  and import its module in
app/jobs/__init__.py. No Redis or Celery needed at our size. The first line of its docstring is what
Settings > Background jobs shows about it.

Each job can be switched off on its own there (job_settings, `jobs.manage`); app.ini jobs_enabled stays the master
switch. Every run saves how it went (ok / failed / timeout, its result or error) in job_settings.
"""

import asyncio
import json
import logging
import time
import uuid
import zlib
from datetime import datetime, timezone
from typing import Awaitable, Callable
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal
from app.core.logs import request_id_var
from app.core.modules import running
from app.models.job_setting import JobSetting

log = logging.getLogger("app.jobs")
JobFn = Callable[[AsyncSession], Awaitable[dict | None]]
JOBS: dict[str, JobFn] = {}
ANY_TIME: set[str] = set()  # jobs that also run outside jobs_hours (e.g. emails)
JOB_MODULE: dict[str, str] = {}  # job -> portal area (config/modules.ini)
last_tick: float | None = None  # time.monotonic() of the last finished loop round (health check)


def loop_is_alive() -> bool:
    """False when the jobs loop has stopped or is stuck (SLA alerts and emails would silently stop)."""
    if last_tick is None:
        return True  # not started yet (or disabled in tests)
    allowed = 3 * cfg().app.jobs_interval_seconds + cfg().app.job_timeout_seconds * max(1, len(JOBS))
    return time.monotonic() - last_tick < allowed


def job(name: str, any_time: bool = False, module: str | None = None):
    """module: the portal area the job belongs to (config/modules.ini); skipped while it is `off`."""

    def register(fn: JobFn) -> JobFn:
        JOBS[name] = fn
        if any_time:
            ANY_TIME.add(name)
        if module:
            JOB_MODULE[name] = module
        return fn

    return register


def should_run(name: str, working: bool) -> bool:
    """Run on this tick? Inside job hours (or an any-time job), and its portal area not switched off."""
    area = JOB_MODULE.get(name)
    return (working or name in ANY_TIME) and (area is None or running(area))


def in_job_hours(now: datetime | None = None) -> bool:
    c = cfg().app
    now = now or datetime.now(ZoneInfo(c.timezone))
    if now.weekday() == 6:  # Sunday
        return False
    start, end = c.jobs_hours.split("-")
    return start <= now.strftime("%H:%M") < end


async def _save_run(
    name: str, started: datetime, status: str, result: dict | None, error: str, manual: bool
) -> None:
    """How this run went, in its own session (a failed job's session was rolled back). Never breaks the loop."""
    values = {
        "last_started_at": started,
        "last_finished_at": datetime.now(timezone.utc),
        "last_status": status,  # ok | failed | timeout | cancelled | skipped (Run now while running)
        "last_result": result,
        "last_error": error[:2000],
        "last_manual": manual,
        "updated_at": datetime.now(
            timezone.utc
        ),  # every saved run moves it (the page waits for it to change)
    }
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(
                insert(JobSetting)
                .values(name=name, **values)
                .on_conflict_do_update(index_elements=["name"], set_=values)
            )
            await db.commit()
    except Exception:
        log.exception("job.save_run_failed", extra={"job": name})


async def disabled_jobs() -> set[str]:
    """Jobs switched off in Settings > Background jobs. If the database can't be read, none (as before)."""
    try:
        async with AsyncSessionLocal() as db:
            return set((await db.scalars(select(JobSetting.name).where(JobSetting.enabled.is_(False)))).all())
    except Exception:
        log.exception("jobs.read_settings_failed")
        return set()


async def run_job(name: str, manual: bool = False) -> dict | None:
    """Run one job now (also used by tests and the "Run now" button: manual=True)."""
    run_id = uuid.uuid4().hex[:8]
    token = request_id_var.set(f"job-{run_id}")
    try:
        return await _run(name, manual, run_id)
    finally:
        request_id_var.reset(token)


async def _run(name: str, manual: bool, run_id: str) -> dict | None:
    started, skipped = datetime.now(timezone.utc), False
    log.info("job.started", extra={"job": name, "job_run_id": run_id})
    try:
        async with AsyncSessionLocal() as db:
            lock_key = zlib.crc32(name.encode())
            got = await db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": lock_key})
            if not got:
                log.info("job.skipped_locked", extra={"job": name, "job_run_id": run_id})
                skipped = True
            else:
                limit = cfg().app.job_timeout_seconds
                try:
                    async with asyncio.timeout(limit) as timer:
                        result = await JOBS[name](db) or {}
                except TimeoutError as e:
                    if timer.expired():  # our limit, not a timeout inside the job (SMTP, connect)
                        raise _OverTime() from e
                    raise
                await db.commit()
    except _OverTime:
        log.exception("job.failed", extra={"job": name, "job_run_id": run_id})
        await _save_run(
            name, started, "timeout", None, f"Stopped after {cfg().app.job_timeout_seconds} s", manual
        )
        return None
    except asyncio.CancelledError:  # shutdown or redeploy in the middle: say so, then let it stop
        log.warning("job.cancelled", extra={"job": name, "job_run_id": run_id})
        await asyncio.shield(
            _save_run(name, started, "cancelled", None, "Stopped part way (server restart)", manual)
        )
        raise
    except Exception as e:
        log.exception("job.failed", extra={"job": name, "job_run_id": run_id})
        await _save_run(name, started, "failed", None, _short_error(e), manual)
        return None
    if skipped:  # after the session is closed: one click never holds two connections
        if manual:  # Run now clicked while it runs: say so, never over the running one's own result
            await _save_skipped(name, started)
        return None
    # The work is saved: nothing below may turn this run into a "failed" one
    try:
        log.info("job.finished", extra={"job": name, "job_run_id": run_id, "result": _jsonable(result)})
        await _save_run(name, started, "ok", _jsonable(result), "", manual)
    except Exception:
        log.exception("job.bookkeeping_failed", extra={"job": name, "job_run_id": run_id})
    return result


class _OverTime(Exception):
    """The job ran past job_timeout_seconds."""


def _short_error(e: Exception) -> str:
    """What the page shows: only the error's type. Its text can hold personal data (SQL values, a client's email in
    an SMTP reply), so the full error stays in the server log only."""
    return f"{type(e).__name__} (details in the server log)"


async def _save_skipped(name: str, started: datetime) -> None:
    """Only while the running one hasn't saved a newer result: its own result always wins."""
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(
                insert(JobSetting).values(name=name).on_conflict_do_nothing(index_elements=["name"])
            )
            await db.execute(
                update(JobSetting)
                .where(
                    JobSetting.name == name,
                    or_(JobSetting.last_finished_at.is_(None), JobSetting.last_finished_at < started),
                )
                .values(
                    last_status="skipped",
                    last_error="Already running: this click did nothing",
                    last_manual=True,
                    updated_at=datetime.now(timezone.utc),  # each skipped click moves it too
                )
            )
            await db.commit()
    except Exception:
        log.exception("job.save_run_failed", extra={"job": name})


def _jsonable(result: dict) -> dict:
    """A job's result as plain JSON (dates and the like become text). Never raises: odd keys become text."""
    try:
        return json.loads(json.dumps({str(k): v for k, v in result.items()}, default=str))
    except Exception:
        return {"result": str(result)[:500]}


async def loop() -> None:
    """Never ends on its own: any error is logged and the next round runs as usual."""
    global last_tick
    while True:
        interval = 60
        try:
            if cfg().app.jobs_enabled:
                working = in_job_hours()
                off = await disabled_jobs()
                for name in list(JOBS):
                    if name not in off and should_run(name, working):
                        await run_job(name)
            interval = cfg().app.jobs_interval_seconds
        except Exception:  # CancelledError is not an Exception, so shutdown still stops the loop
            log.exception("jobs.loop_error")
        last_tick = time.monotonic()
        await asyncio.sleep(interval)
