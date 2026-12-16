"""The attendance feed for the laptop-monitoring server.

How the monitoring server reads events (monitering/backend/app/services/crm_sync.py apply_changes):
- each event id is applied once, sorted by `at`, and never edited afterwards;
- punch_in opens a session only if none is open; punch_out closes the open one (and its open break);
- break_start / break_end count only inside an open session.
So per person the events here must ALWAYS go punch_in -> (break_start -> break_end)* -> punch_out, with `at` going
forward; punch_out may also come straight after break_start. A session is open until its punch_out, whatever the
last event is. Every write holds a per-person lock and checks the last event.
Lock order, everywhere: the attendance row, then the break, then this per-person lock.

Three things keep it in step with real life:
1. check-in / check-out write an event in the same transaction as the punch;
2. a forgotten check-out: the `monitoring_auto_out` job ends it at shift end + grace (and check_in closes an
   open one first), so the laptop is not tracked all night and does not lock the next morning;
3. a regularization only sends a check-out that closes a day still open here. Moving a time that was
   already sent is not sent: the monitoring server cannot take a correction (it would make a ghost session).

No waiting: the moment a transaction that wrote events (or changed a person) commits, `_after_commit`
starts a push to the monitoring server (POST /api/crm/attendance/push, /api/crm/employees/push). The push
sends each person's recent events in order, read after the commit, so two pushes arriving in either order
give the same result (monitoring applies each id once). The 30 s poll stays only as a safety net.

The shift maths (when an open check-in is closed) is in app/services/monitoring_link/shift_math.py, the feed the
monitoring server reads (changes, events, employees) in app/services/monitoring_link/feed.py.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlalchemy import delete, event, inspect, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core.clock import tz as _tz
from app.core.config import settings
from app.core.config.ini import cfg, portal_ready
from app.core.database import AsyncSessionLocal
from app.core.modules import running, visible
from app.jobs.runner import job
from app.models.monitoring_link import AttendanceEvent
from app.models.user import User
from app.services import notification_service
from app.services.monitoring_link.feed import IN, LISTED, OUT, _db_now, _employee_out, _open_sessions, _out
from app.services.monitoring_link.shift_math import ONE_SECOND, _shift_of, _window, auto_out_at, shift_day

log = logging.getLogger(__name__)

BREAK_START, BREAK_END = "break_start", "break_end"
MEETING = "meeting"  # break_type of a meeting's break_start
LOCK_SPACE = 7337  # pg_advisory_xact_lock(LOCK_SPACE, user_id): one writer per person at a time
PURGE_CHUNK = 5_000  # attendance events deleted per run (the job runs every minute; it catches up)


# ---------- Writing (one rule: in, breaks, out; see the top) ----------
async def _lock(db: AsyncSession, user_id: int) -> None:
    await db.execute(
        text("SELECT pg_advisory_xact_lock(:space, :uid)"), {"space": LOCK_SPACE, "uid": user_id}
    )


async def last_event(db: AsyncSession, user_id: int) -> AttendanceEvent | None:
    return await db.scalar(
        select(AttendanceEvent)
        .where(AttendanceEvent.user_id == user_id)
        .order_by(AttendanceEvent.at.desc(), AttendanceEvent.id.desc())
        .limit(1)
    )


async def _session_in(db: AsyncSession, last: AttendanceEvent) -> datetime:
    """When the open session that `last` belongs to was checked in."""
    if last.event == IN:
        return last.at
    at = await db.scalar(
        select(AttendanceEvent.at)
        .where(
            AttendanceEvent.user_id == last.user_id,
            AttendanceEvent.event == IN,
            AttendanceEvent.at <= last.at,
        )
        .order_by(AttendanceEvent.at.desc(), AttendanceEvent.id.desc())
        .limit(1)
    )
    return at or last.at


def _add(
    db: AsyncSession,
    user_id: int,
    event: str,
    at: datetime,
    source: str,
    ref: str = "",
    break_type: str | None = None,
) -> AttendanceEvent:
    ev = AttendanceEvent(user_id=user_id, event=event, at=at, source=source, ref=ref, break_type=break_type)
    db.add(ev)
    return ev


async def on_check_in(db: AsyncSession, user_id: int, now: datetime) -> None:
    """Called by attendance_service.check_in, inside its transaction."""
    await _lock(db, user_id)
    last = await last_event(db, user_id)
    if last is not None and last.event != OUT:
        # The last session was never closed (auto-out didn't run: jobs off, server down). Close it first,
        # or the monitoring server ignores this check-in and keeps the old session open. Same time the
        # auto-out job would have used, so a forgotten check-out never becomes a 16-hour day.
        close_at = auto_out_at(await _session_in(db, last), await _shift_of(db, user_id))
        _add(
            db,
            user_id,
            OUT,
            max(last.at + ONE_SECOND, min(now - ONE_SECOND, close_at)),
            "auto",
            "before_check_in",
        )
    at = now if last is None else max(now, last.at + 2 * ONE_SECOND)
    _add(db, user_id, IN, at, "punch")
    await db.flush()


async def on_check_out(db: AsyncSession, user_id: int, now: datetime) -> None:
    """Called by attendance_service.check_out, inside its transaction."""
    await _lock(db, user_id)
    last = await last_event(db, user_id)
    if last is None or last.event == OUT:
        return  # already closed here (auto-out came first), or opened before the feed existed
    _add(db, user_id, OUT, max(now, last.at + ONE_SECOND), "punch")
    await db.flush()


async def on_break_start(
    db: AsyncSession, user_id: int, now: datetime, break_type: str | None = None
) -> None:
    """Called by break_service.start (and meeting_service.start with break_type "meeting": the monitoring server
    reads that as a meeting), inside its transaction."""
    await _lock(db, user_id)
    last = await last_event(db, user_id)
    if last is None or last.event not in (IN, BREAK_END):
        return  # already closed here (auto-out came first): monitoring is off, nothing to pause
    source = "meeting" if break_type == MEETING else "break"
    _add(db, user_id, BREAK_START, max(now, last.at + ONE_SECOND), source, break_type=break_type)
    await db.flush()


async def on_break_end(db: AsyncSession, user_id: int, now: datetime) -> None:
    """Called by break_service.end and meeting_service (a meeting is a break of type "meeting" here), inside its
    transaction. `now` may be earlier than the real now (a meeting rejected past its approval mark ends there)."""
    await _lock(db, user_id)
    last = await last_event(db, user_id)
    if last is None or last.event != BREAK_START:
        return
    planned = await planned_out(db, last)
    if now >= planned:  # auto-out is due: close the session, or tracking would start again late at night
        _add(db, user_id, OUT, max(planned, last.at + ONE_SECOND), "auto", "shift_end")
    else:
        _add(db, user_id, BREAK_END, max(now, last.at + ONE_SECOND), "break")
    await db.flush()


async def on_regularization(
    db: AsyncSession,
    user_id: int,
    day: date,
    check_out_at: datetime | None,
    reg_id: int,
    now: datetime | None = None,
) -> None:
    """Called when a regularization is approved. Sends only "close the day that is still open here"."""
    now = now or datetime.now(timezone.utc)
    if check_out_at is None or check_out_at > now:
        return
    await _lock(db, user_id)
    last = await last_event(db, user_id)
    if last is None or last.event == OUT:
        return
    last_in = await _session_in(db, last)
    if check_out_at <= last_in or shift_day(last_in, await _shift_of(db, user_id)) != day:
        return
    # A check-out before a break that was already sent: close just after it (sent events can't be moved)
    _add(db, user_id, OUT, max(check_out_at, last.at + ONE_SECOND), "regularization", f"reg:{reg_id}")
    await db.flush()


# ---------- Forgotten check-outs ----------
async def planned_out(db: AsyncSession, last: AttendanceEvent) -> datetime:
    """When the open session that `last` belongs to is closed if nobody checks out."""
    return auto_out_at(await _session_in(db, last), await _shift_of(db, last.user_id))


@job("monitoring_auto_out", any_time=True, module="monitoring")
async def auto_out(db: AsyncSession, now: datetime | None = None) -> dict:
    """Close check-ins left open past shift end + grace. CRM attendance is not changed (the person still
    sends a missed-punch request), except that a break left open ends; monitoring stops.
    One commit per person: one long transaction would hold everyone's lock (their check-ins wait) and save
    rows the feed has already read past. Safe to run again: each person is re-checked under their lock.
    No age limit: check-ins left open while the jobs (or the area) were off are closed too, but quietly: only
    recent ones are told, and only people who can see monitoring (with `admin`, the pilot stays private)."""
    now = now or datetime.now(timezone.utc)
    closed = 0
    from app.services import break_service, meeting_service  # they import this module

    for ev_id, user_id, last_in in await _open_sessions(db):
        at = auto_out_at(last_in, await _shift_of(db, user_id))
        if at > now:
            continue
        b = await break_service.lock_open_break(db, user_id)  # before our lock (lock order)
        m = await meeting_service.lock_open_meeting(db, user_id)
        await _lock(db, user_id)
        last = await last_event(db, user_id)
        if last is None or last.id != ev_id:
            await db.commit()  # they checked out (or in again) since we looked: just let go of the lock
            continue
        planned, at = at, max(at, last.at + ONE_SECOND)  # a break event may be later than the planned time
        _add(db, user_id, OUT, at, "auto", "shift_end")
        if (
            b is not None and b.started_at < planned
        ):  # a later one is someone working late: they end it themselves
            break_service.close(db, b, at, "auto", None)
        if m is not None and m.started_at < planned:
            meeting_service.close(db, m, at, "auto", None)
        user = await db.get(User, user_id)
        recent = now - at <= timedelta(hours=cfg().monitoring_link.auto_out_notify_hours)
        if recent and user is not None and visible(user, "monitoring"):
            local = at.astimezone(_tz()).strftime("%H:%M")
            notification_service.notify(
                db,
                [user_id],
                "monitoring.auto_out",
                f"Employee Monitoring stopped at {local}",
                "You did not check out. If you were still working, send a missed-punch request.",
                "/employee/attendance",
            )
            await notification_service.copy_to_admins(
                db,
                "monitoring.auto_out",
                f"{user.name} did not check out: monitoring stopped at {local}",
                "",
                "/admin/team-attendance",
                told=[user_id],
            )
        await db.commit()
        closed += 1
    return {"closed": closed}


# No portal area on purpose: punches write events even while `monitoring` is off (so the feed is right the
# day it is switched on), so the clean-up must run then too.
@job("monitoring_events_purge", any_time=True)
async def purge_events(db: AsyncSession, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    if not portal_ready():  # keep_events_days may be changed in the portal: never delete on the file's value
        return {"skipped": "portal settings not read yet"}
    keep = timedelta(days=cfg().monitoring_link.keep_events_days)
    # In chunks (like the notification clean-up): a first clean-up after a long time off must not hold the table
    old = select(AttendanceEvent.id).where(AttendanceEvent.created_at < now - keep).limit(PURGE_CHUNK)
    purged = (await db.execute(delete(AttendanceEvent).where(AttendanceEvent.id.in_(old)))).rowcount
    await db.commit()
    return {"purged": purged or 0}


# ---------- Push: tell the monitoring server the moment something is saved ----------
# What the monitoring server needs to know about a person (any other column changing is not pushed)
EMPLOYEE_FIELDS = ("name", "email", "branch", "reporting_to", "status")
_PENDING_EVENTS, _PENDING_PEOPLE = "monitoring_push_events", "monitoring_push_people"
_tasks: set[asyncio.Task] = set()  # running pushes (a task nobody holds can be garbage-collected mid-way)
_client: httpx.AsyncClient | None = None


def push_configured() -> bool:
    return bool(settings.MONITORING_BASE_URL and settings.MONITORING_API_KEY) and running("monitoring")


def http() -> httpx.AsyncClient:
    """One client for the whole process: its connection stays open, so a push doesn't pay for a new one."""
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            base_url=settings.MONITORING_BASE_URL.rstrip("/"),
            headers={"X-Api-Key": settings.MONITORING_API_KEY},
        )
    return _client


@event.listens_for(Session, "after_flush")
def _collect(session: Session, _ctx) -> None:
    """Note who changed in this transaction (the lists are still pre-flush here; history is still there)."""
    for obj in list(session.new) + list(session.dirty):
        if isinstance(obj, AttendanceEvent) and obj in session.new:
            session.info.setdefault(_PENDING_EVENTS, set()).add(obj.user_id)
        elif isinstance(obj, User):
            state = inspect(obj)
            if obj in session.new or any(state.attrs[f].history.has_changes() for f in EMPLOYEE_FIELDS):
                session.info.setdefault(_PENDING_PEOPLE, set()).add(obj.id)


@event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    people_events = session.info.pop(_PENDING_EVENTS, set())
    people = session.info.pop(_PENDING_PEOPLE, set())
    if not (people_events or people) or not push_configured():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:  # a script without an event loop (seed, alembic): the poll catches up
        return
    task = loop.create_task(push(people_events, people))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


@event.listens_for(Session, "after_rollback")
def _forget(session: Session) -> None:
    session.info.pop(_PENDING_EVENTS, None)
    session.info.pop(_PENDING_PEOPLE, None)


async def push(people_events: set[int], people: set[int]) -> None:
    """Runs right after the commit, in its own session (so it reads only committed rows). Never raises: a
    failed push is logged and the monitoring server's poll picks the change up."""
    try:
        async with AsyncSessionLocal() as db:
            if people:
                rows = (
                    await db.scalars(select(User).where(User.id.in_(people), User.status.in_(LISTED)))
                ).all()
                if rows:
                    await _post("/api/crm/employees/push", {"employees": [_employee_out(u) for u in rows]})
            if people_events:
                since = (await _db_now(db)) - _window()
                evs = (
                    await db.scalars(
                        select(AttendanceEvent)
                        .where(
                            AttendanceEvent.user_id.in_(people_events),
                            # or just written: closing an old check-in has an old `at`, and
                            # without it monitoring would ignore the new check-in after it
                            or_(AttendanceEvent.at > since, AttendanceEvent.created_at > since),
                        )
                        .order_by(AttendanceEvent.at, AttendanceEvent.id)
                    )
                ).all()
                if evs:
                    await _post("/api/crm/attendance/push", {"changes": [_out(e) for e in evs]})
    except Exception:
        log.exception("monitoring.push_failed")


async def _post(path: str, body: dict) -> None:
    r = await http().post(path, json=body, timeout=cfg().monitoring_link.push_timeout_seconds)
    if r.status_code >= 400:
        log.warning("monitoring.push_refused", extra={"path": path, "status": r.status_code})


async def wait_for_pushes() -> None:
    """Tests: wait until every push started so far has finished."""
    while _tasks:
        await asyncio.gather(*list(_tasks), return_exceptions=True)
