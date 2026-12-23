import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.router import api_router
from app.core.config import production_problems, settings
from app.core.config.ini import env_problems, public_config
from app.core.database import engine, get_db
from app.core.errors import AppError, install_error_handlers
from app.core.logs import RequestContextMiddleware, setup_logging
from app.core.sentry import start_sentry
from app.jobs import runner
from app.services import (  # noqa: F401  (importing them registers their background jobs)
    assign,
    board,
    bot_service,
    config_override_service,
    daily_summary_service,
    file_service,
    jobs_service,
    leads,
    leads_hub,
    monitoring_link_service,
    monitoring_service,
    notification_service,
    reminder_service,
    site_insights_service,
    ticket_sla_service,
)

setup_logging()
start_sentry(settings.SENTRY_DSN_API, settings.APP_ENV, settings.TAG)
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if problems := production_problems(settings):
        for p in problems:
            log.critical("config.unsafe_for_production", extra={"problem": p})
        raise RuntimeError("Refusing to start in production: " + "; ".join(problems))
    # Misspelt or out-of-range KJS__* env values (R97.iii). Logged loudly, never blocks the start:
    # a bad value only keeps that file's last good values (ini.py), and a refused start takes the site down.
    for p in env_problems():
        log.error("config.env_invalid", extra={"problem": p})
    log.info("app.started", extra={"env": settings.APP_ENV, "jobs": list(runner.JOBS)})
    # Tests run jobs directly (runner.run_job), never on a timer.
    # Job settings changed in the portal (plan B2): read now and every few seconds. Jobs and the start-up clean-up
    # wait until they were read once, else a restart would run them on the file's values (e.g. delete visitor
    # events the portal says to keep). Start-up itself never waits for it.
    refresher = (
        None if settings.APP_ENV == "test" else asyncio.create_task(config_override_service.refresh_loop())
    )
    task = None if settings.APP_ENV == "test" else asyncio.create_task(_jobs_after_portal_settings())
    if task:
        task.add_done_callback(_loop_ended)
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    if refresher:
        refresher.cancel()
        with suppress(asyncio.CancelledError):
            await refresher
    await jobs_service.stop_running()  # Run now clicks still going: stopped and saved as cancelled first
    await engine.dispose()  # close DB connections cleanly
    log.info("app.stopped")


PORTAL_WAIT_SECONDS = 120  # jobs wait this long for the portal values at start, then run on the files' values


async def _jobs_after_portal_settings() -> None:
    try:
        await asyncio.wait_for(config_override_service.loaded.wait(), PORTAL_WAIT_SECONDS)
    except TimeoutError:
        # The table can't be read (database down, or migration 0051 not run yet). Jobs must not stop for good:
        # they start on the files' values. Clean-ups by keep days still wait (ini.portal_ready).
        log.critical("config_overrides.not_loaded_jobs_start_on_files")
    # Old visitor events go even while background jobs are off (app.ini jobs_enabled). Never stops the jobs.
    try:
        await site_insights_service.cleanup_at_start()
    except Exception:
        log.exception("site_insights.cleanup_at_start_failed")
    await runner.loop()


def _loop_ended(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception():
        log.critical("jobs.loop_died", exc_info=task.exception())


app = FastAPI(
    title="KJS India Digital Platform API",
    version="0.2.0",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",  # no API map for strangers
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS.split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["content-type", "x-requested-with", "x-request-id", "idempotency-key"],
)
app.add_middleware(RequestContextMiddleware)  # added last = runs first: request ID + timing log
install_error_handlers(app)

app.include_router(api_router, prefix="/api/v1")


@app.get("/api/health")
async def health():
    """Is the process alive? (no DB call, so it's cheap for uptime checks)"""
    return {"status": "ok", "service": "kjs-api"}


@app.get("/api/health/ready")
async def ready(db: AsyncSession = Depends(get_db)):
    """Can we actually serve requests? Checks the database and that background jobs still run."""
    await db.execute(text("SELECT 1"))
    if not runner.loop_is_alive():
        raise AppError(503, "jobs_stalled", "Background jobs have stopped (SLA alerts, emails).")
    return {"status": "ready", "database": "ok", "jobs": "ok"}


@app.get("/api/public/config")
async def config_for_frontend():
    """Safe values only (feature switches, site name). Never secrets."""
    return public_config()
