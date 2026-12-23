"""Sentry: tells us when the backend crashes. All Sentry code of the backend is in this file.

Off when SENTRY_DSN_API is empty. To remove it for good: this file, tests/test_sentry.py, the two lines in main.py,
SENTRY_DSN_API and TAG in core/config, and sentry-sdk in requirements.txt.

How: every log.error / log.exception / log.critical line becomes one Sentry issue. Nothing else is collected: none of
Sentry's own hooks into requests, SQL or HTTP calls are switched on, and no tracing. The full text stays in our own
logs; the request_id tag on the issue finds it there (docs/debugging.md 6.ii).
"""

import logging
import re

import sentry_sdk
from sentry_sdk.integrations.atexit import AtexitIntegration
from sentry_sdk.integrations.dedupe import DedupeIntegration
from sentry_sdk.integrations.logging import LoggingIntegration

from app.core.logs import EMAIL_RE, PHONE_RE, request_id_var

log = logging.getLogger("app.sentry")

# The only `extra=` fields that may leave our server. A new one is left out until it is added here.
SAFE_EXTRA = ("job", "job_run_id", "which", "reason", "problem", "refused", "kept", "notification_id")
# Errors of these packages quote the row or the input itself (names, phones, salaries): their text is never sent
QUOTES_DATA = ("sqlalchemy", "asyncpg", "pydantic", "pydantic_core", "fastapi")
HIDDEN = "(text hidden, see the server log)"
URL_QUERY_RE = re.compile(r"(https?://[^\s'\"?]+)\?[^\s'\"]*")
MAX_TEXT = 300

# Everything Sentry could collect by itself, switched off (all of these are on by default)
COLLECT_NOTHING = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_headers": {"request": {"mode": "off"}},
    "http_bodies": [],
    "url_query_params": {"mode": "off"},
    "graphql": {"document": False, "variables": False},
    "gen_ai": {"inputs": False, "outputs": False},
    "mcp": {"inputs": False, "outputs": False},
    "database_query_data": False,
    "queues": False,
    "stack_frame_variables": False,
}


def _safe(value) -> str:
    """First line only, without emails, phones or the part of a link after "?" (it can hold a key)."""
    first = (str(value).strip().splitlines() or [""])[0]
    # Masked always: logs.mask() can be switched off on a laptop (show_personal_data)
    text = PHONE_RE.sub(r"\1***\2", EMAIL_RE.sub(r"\1***\2", URL_QUERY_RE.sub(r"\1?***", first)))
    return text[:MAX_TEXT]


def clean_event(event: dict, hint: dict) -> dict:
    """Runs on every issue just before it is sent. If it fails, Sentry drops the issue: nothing goes out uncleaned."""
    for key in ("request", "user", "breadcrumbs", "modules"):
        event.pop(key, None)
    for exc in (event.get("exception") or {}).get("values") or []:
        package = (exc.get("module") or "").split(".")[0]
        exc["value"] = HIDDEN if package in QUOTES_DATA else _safe(exc.get("value") or "")
    if entry := event.get("logentry"):
        event["logentry"] = {"message": _safe(entry.get("formatted") or entry.get("message") or "")}
    extra = event.get("extra") or {}
    event["extra"] = {k: _safe(extra[k]) for k in SAFE_EXTRA if extra.get(k) is not None}
    # server.error passes its request_id by hand (its handler runs outside the request middleware)
    if rid := extra.get("request_id") or request_id_var.get():
        event["tags"] = {**(event.get("tags") or {}), "request_id": rid}
    return event


def start_sentry(dsn: str, environment: str, release: str = "", **options) -> bool:
    """Call once at startup. Never stops the app: a wrong address is logged and Sentry stays off."""
    if not dsn:
        return False
    try:
        sentry_sdk.init(
            dsn=dsn,
            environment=environment,
            release=release or None,
            server_name="api",
            default_integrations=False,
            auto_enabling_integrations=False,
            integrations=[
                LoggingIntegration(level=None, breadcrumb_level=None, event_level=logging.ERROR),
                DedupeIntegration(),  # uvicorn logs the same crash again: one issue, not two
                AtexitIntegration(),  # sends what is still waiting when the app stops
            ],
            data_collection=COLLECT_NOTHING,
            max_request_body_size="never",
            auto_session_tracking=False,
            before_send=clean_event,
            **options,
        )
    except Exception as e:
        log.warning("sentry.not_started", extra={"reason": type(e).__name__})
        return False
    log.info("sentry.started")
    return True
