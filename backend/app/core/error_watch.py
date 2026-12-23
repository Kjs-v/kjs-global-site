"""Counts the errors our code logs, so the error_alerts job (services/error_alert_service.py) can email about them.

A log handler for error level and up. The same error (same event, type and place) is one group with a count. Kept in
memory only: after a restart the counts start again; the log still has every line.
Only names from our own code are kept, never the text of an error: it can hold a name, a phone number or a key.
"""

import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.core.logs import request_id_var

APP_DIR = Path(__file__).resolve().parents[1]
JOB = "error_alerts"  # the job that sends the alerts: its own failure never makes another alert
MAX_GROUPS = 200  # different errors kept at once: a flood must not fill the memory
EVENT = re.compile(
    r"[a-z0-9_]+(\.[a-z0-9_]+)+"
)  # our event names ("job.failed"); anything else may hold data
REQUEST_ID = re.compile(r"[A-Za-z0-9-]{6,64}")


@dataclass
class Group:
    event: str  # server.error, job.failed, or the logger's name for other packages
    error: str  # KeyError; empty when the line had no exception
    place: str  # services/lead_service.py line 120
    job: str
    count: int
    last_at: datetime
    request_id: str

    @property
    def key(self) -> tuple[str, str, str, str]:
        return (self.event, self.error, self.place, self.job)


def _in_app(path: str) -> str:
    try:
        return Path(path).resolve().relative_to(APP_DIR).as_posix()
    except (ValueError, OSError):
        return ""


def _place(record: logging.LogRecord, exc: BaseException | None) -> str:
    """The last line of our own code the error went through, else the line that logged it."""
    found, tb = "", exc.__traceback__ if exc else None
    while tb:
        if file := _in_app(tb.tb_frame.f_code.co_filename):
            found = f"{file} line {tb.tb_lineno}"
        tb = tb.tb_next
    if not found and (file := _in_app(record.pathname)):
        found = f"{file} line {record.lineno}"
    return found


class ErrorWatch(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.clear()

    def clear(self) -> None:
        self.waiting: dict[tuple, Group] = {}
        self.told: dict[tuple, float] = {}  # group -> when it was last taken (time.monotonic)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._count(record)
        except Exception:  # never breaks the request that logged the error
            self.handleError(record)

    def _count(self, record: logging.LogRecord) -> None:
        exc = record.exc_info[1] if isinstance(record.exc_info, tuple) else None
        if exc is not None:
            if getattr(exc, "_kjs_counted", False):
                return  # uvicorn logs a crash again after our own handler did
            try:
                exc._kjs_counted = True  # type: ignore[attr-defined]
            except AttributeError:
                pass
        job = getattr(record, "job", None)
        if job == JOB:
            return
        msg = record.msg if isinstance(record.msg, str) else ""
        rid = str(getattr(record, "request_id", None) or request_id_var.get() or "")
        new = Group(
            event=msg if EVENT.fullmatch(msg) else record.name,
            error=type(exc).__name__ if exc else "",
            place=_place(record, exc),
            job=job if isinstance(job, str) else "",
            count=1,
            last_at=datetime.fromtimestamp(record.created, timezone.utc),
            request_id=rid if REQUEST_ID.fullmatch(rid) else "",
        )
        self._add(new)

    def _add(self, g: Group) -> None:
        """Under the handler's lock: logging holds it around emit()."""
        old = self.waiting.get(g.key)
        if old is None:
            if len(self.waiting) < MAX_GROUPS:
                self.waiting[g.key] = g
            return
        old.count += g.count
        if g.last_at >= old.last_at:
            old.last_at, old.request_id = g.last_at, g.request_id

    def take(self, wait_minutes: int) -> list[Group]:
        """The groups to tell about now. One told less than wait_minutes ago stays and keeps counting."""
        now = time.monotonic()
        with self.lock:
            self.told = {k: at for k, at in self.told.items() if now - at < wait_minutes * 60}
            out = [g for k, g in self.waiting.items() if k not in self.told]
            for g in out:
                del self.waiting[g.key]
                self.told[g.key] = now
        return out

    def put_back(self, groups: list[Group]) -> None:
        """The alert could not be saved: tell about these the next time."""
        with self.lock:
            for g in groups:
                self.told.pop(g.key, None)
                self._add(g)


watch = ErrorWatch()


def start_error_watch() -> None:
    """Call once at startup, after setup_logging()."""
    root = logging.getLogger()
    if watch not in root.handlers:
        root.addHandler(watch)
