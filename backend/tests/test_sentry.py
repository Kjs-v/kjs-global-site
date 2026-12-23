"""Sentry (app/core/sentry.py): crashes are reported once, without personal data, and it never stops the app."""

import json
import logging

import pytest
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sentry_sdk.transport import Transport
from sqlalchemy.exc import DataError

from app.core.errors import install_error_handlers
from app.core.logs import RequestContextMiddleware
from app.core.sentry import HIDDEN, start_sentry

DSN = "https://public@example.invalid/1"
log = logging.getLogger("app.test_sentry")


@pytest.fixture
def sent():
    """Sentry switched on, its events kept in a list instead of sent."""
    events = []

    class Keep(Transport):
        def capture_envelope(self, envelope):
            events.extend(i.payload.json for i in envelope.items if i.type == "event")

    assert start_sentry(DSN, "test", "abc123", transport=Keep)
    yield events
    sentry_sdk.get_client().close()
    sentry_sdk.get_global_scope().set_client(None)


def _text(event) -> str:
    """The event as sent, without the lines of our own code around the crash (here they hold the test's secrets)."""
    for exc in event["exception"]["values"]:
        for frame in exc["stacktrace"]["frames"]:
            for key in ("pre_context", "context_line", "post_context"):
                frame.pop(key, None)
    return json.dumps(event)


def test_off_without_an_address_and_a_wrong_one_never_stops_the_app():
    assert start_sentry("", "test") is False
    assert start_sentry("not an address", "test") is False


def test_only_errors_are_sent(sent):
    log.info("lead.created")
    log.warning("login.failed")
    assert sent == []
    log.error("config.invalid", extra={"reason": "port is not a number"})
    assert len(sent) == 1
    assert sent[0]["logentry"]["message"] == "config.invalid"
    assert sent[0]["extra"] == {"reason": "port is not a number"}
    assert (sent[0]["environment"], sent[0]["release"]) == ("test", "abc123")


def test_a_crash_in_a_request_is_one_issue_with_its_request_id_and_nothing_from_the_request(sent):
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)

    class Body(BaseModel):
        note: str

    @app.post("/crash")
    async def crash(body: Body):
        local_secret = body.note
        try:
            raise RuntimeError("could not save")
        except RuntimeError:
            # as uvicorn does after our handler: the same exception logged again
            logging.getLogger("uvicorn.error").exception("Exception in ASGI application")
            assert local_secret
            raise

    r = TestClient(app, raise_server_exceptions=False).post(
        "/crash?q=query-secret",
        json={"note": "body-secret"},
        headers={
            "x-request-id": "trace-me-123",
            "cookie": "kjs_session=cookie-secret",
            "x-test": "header-secret",
        },
    )
    assert r.status_code == 500 and r.json()["request_id"] == "trace-me-123"
    assert len(sent) == 1
    assert sent[0]["exception"]["values"][-1]["value"] == "could not save"
    assert sent[0]["tags"]["request_id"] == "trace-me-123"
    text = _text(sent[0])
    for secret in ("query-secret", "body-secret", "cookie-secret", "header-secret"):
        assert secret not in text, secret


def test_personal_data_is_removed(sent):
    try:
        raise ValueError(
            "no mail for asha.rao@example.com, +91 97037 35666, https://x.example/a?key=url-secret now\nrow: line-secret"
        )
    except ValueError:
        log.exception(
            "mail.failed", extra={"person": "Asha Rao", "api_token": "token-secret", "job": "send_emails"}
        )
    text = _text(sent[0])
    for secret in ("asha.rao", "37 35666", "url-secret", "line-secret", "Asha Rao", "token-secret"):
        assert secret not in text, secret
    assert sent[0]["extra"] == {"job": "send_emails"}


def test_the_text_of_a_database_error_is_never_sent(sent):
    try:
        raise DataError("INSERT INTO users", {"name": "Asha Rao"}, Exception("bad value: 'Asha Rao'"))
    except DataError:
        log.exception("job.failed")
    assert sent[0]["exception"]["values"][-1]["type"] == "DataError"
    assert sent[0]["exception"]["values"][-1]["value"] == HIDDEN
    assert "Asha Rao" not in _text(sent[0])
