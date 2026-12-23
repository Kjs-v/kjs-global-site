"""Counting errors for the alerts (core/error_watch.py): grouped, no personal data, never breaks the caller."""

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.core import error_watch
from app.core.error_watch import ErrorWatch
from app.services.error_alert_service import alert_text

BACKEND = Path(__file__).parent.parent


@pytest.fixture
def w():
    """A counter of its own on one logger, not the app's."""
    watch, log = ErrorWatch(), logging.getLogger("app.test_watch")
    log.addHandler(watch)
    yield watch
    log.removeHandler(watch)


log = logging.getLogger("app.test_watch")


def _crash(text: str = "boom") -> None:
    try:
        raise ValueError(text)
    except ValueError:
        log.exception("job.failed", extra={"job": "send_emails", "request_id": "trace-me-123"})


def test_the_same_error_a_hundred_times_is_one_group(w):
    for i in range(100):
        _crash(f"different text {i}")
    log.error("config.invalid")
    log.warning("login.failed")  # not an error
    groups = w.take(60)
    assert [(g.event, g.error, g.count) for g in groups] == [
        ("job.failed", "ValueError", 100),
        ("config.invalid", "", 1),
    ]


def test_told_again_only_after_the_wait_with_the_count_since(w, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(error_watch.time, "monotonic", lambda: now[0])
    _crash()
    assert len(w.take(60)) == 1
    _crash()
    _crash()
    now[0] += 59 * 60
    assert w.take(60) == []
    now[0] += 2 * 60
    assert [g.count for g in w.take(60)] == [2]


def test_put_back_is_told_the_next_time_with_what_came_meanwhile(w):
    _crash()
    groups = w.take(60)
    _crash()
    w.put_back(groups)
    assert [g.count for g in w.take(60)] == [2]


def test_nothing_personal_in_the_alert(w):
    _crash("asha.rao@example.com +91 97037 35666 token-secret")
    log.error("Could not reach asha.rao@example.com")  # not one of our event names
    log.error("mail.failed", extra={"person": "Asha Rao", "request_id": "x asha.rao@example.com"})
    title, body = alert_text(w.take(60))
    assert title == "3 different errors on the site"
    for secret in ("asha", "Asha", "35666", "token-secret"):
        assert secret not in title + body, secret
    assert "job.failed, ValueError" in body and "request trace-me-123" in body


def test_one_crash_logged_twice_counts_once_and_its_place_is_our_code(w):
    try:
        error_watch.REQUEST_ID.fullmatch(None)
    except TypeError as e:
        log.error("server.error", exc_info=e)
        log.error("Exception in ASGI application", exc_info=e)  # what uvicorn does after our handler
    assert [g.count for g in w.take(60)] == [1]
    try:
        alert_text([None])  # fails inside our own code
    except AttributeError:
        log.exception("server.error")
    assert w.take(60)[0].place.startswith("services/error_alert_service.py line ")


def test_its_own_failure_is_not_counted_and_a_flood_stays_small(w):
    log.error("job.failed", extra={"job": error_watch.JOB})
    assert w.take(60) == []
    for i in range(error_watch.MAX_GROUPS + 50):
        log.error(f"flood.n{i}")
    assert len(w.waiting) == error_watch.MAX_GROUPS
    body = alert_text(w.take(60))[1]
    missing = [i for i in range(error_watch.MAX_GROUPS) if f" flood.n{i}: 1 time" not in body]
    assert missing == []  # all are marked as told, so all must be named


def test_a_broken_config_file_at_startup_is_counted(tmp_path):
    """The first config load happens while logging starts: the counter must already listen (a new process)."""
    config = tmp_path / "config"
    shutil.copytree(BACKEND.parent / "config", config)
    (config / "leave.ini").write_text("[leave]\nmax_request_days = many\n", encoding="utf-8")
    code = "import app.main; from app.core.error_watch import watch; print([g.event for g in watch.waiting.values()])"
    env = {**os.environ, "APP_ENV": "test", "CONFIG_DIR": str(config)}
    r = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "config.invalid" in r.stdout.splitlines()[-1], r.stdout


def test_a_problem_in_the_counter_never_reaches_the_caller(w, monkeypatch):
    monkeypatch.setattr(w, "_count", lambda record: 1 / 0)
    monkeypatch.setattr(logging, "raiseExceptions", False)
    log.error("config.invalid")
