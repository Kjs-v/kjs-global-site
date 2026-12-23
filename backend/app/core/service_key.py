"""Login for other servers (not people): the `X-Api-Key` header.

Used by the monitoring feed. A cookie is never enough here, and no user is involved, so the portal-area
check is done here too (require_module needs a logged-in person and would refuse every call).
The key lives only in .env. Nginx also refuses /api/v1/integrations/ from outside (deploy/nginx/default.conf):
the key is the second wall, not the only one.
"""

import hashlib
import hmac
import logging
import time

from fastapi import Request

from app.core.config import settings
from app.core.errors import AppError
from app.core.modules import AREAS, running

log = logging.getLogger(__name__)

MIN_KEY_LENGTH = 32  # a security limit: in code, never in an ini


def require_monitoring_key():
    """Router dependency for the monitoring feed only: its own key (MONITORING_FEED_KEY), then its area
    (`off` -> 404 module_off). Another server gets its own key and its own function, never this one: one
    leaked key must open one feed."""
    area = "monitoring"
    if area not in AREAS:
        raise ValueError(f"unknown area {area!r}")

    async def checker(request: Request) -> None:
        expected = settings.MONITORING_FEED_KEY
        if len(expected) < MIN_KEY_LENGTH:
            # Not set up (or a weak key): closed for everyone, never open with a default
            raise AppError(503, "feed_not_configured", "This feed is not set up on this server.")
        given = request.headers.get("x-api-key", "")
        if not given or not hmac.compare_digest(given.encode(), expected.encode()):
            log.warning("service_key.refused", extra={"area": area})
            raise AppError(401, "bad_service_key", "Missing or wrong API key.")
        if not running(area):
            raise AppError(
                404, "module_off", "This part of the portal isn't available yet.", {"module": area}
            )

    checker.module = area  # read by the route map test (tests/test_modules.py)
    return checker


# ---------- The KJS lead platform (backlog R146) ----------
# Security limits: in code, never in an ini (prompt.md rule 11.iv)
LEAD_AGENT_WINDOW_SECONDS = (
    300  # a signed call older (or newer) than this is refused: a copied call can't be replayed later
)
LEAD_AGENT_MAX_BODY = 1024 * 1024  # 1 MB, the same as Nginx's cap for the API


def lead_agent_signature(secret: str, ts: int, method: str, path: str, body: bytes) -> str:
    """HMAC-SHA256 of "timestamp.METHOD.path.sha256(body)": the scheme the lead platform already uses between its
    agent and its own website (lead/backend/app/leads/auth.py), so both sides share one way of signing."""
    msg = f"{ts}.{method.upper()}.{path}.{hashlib.sha256(body).hexdigest()}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def require_lead_agent_signature():
    """Router dependency for the lead platform's calls only: X-Lead-Agent-Timestamp + X-Lead-Agent-Signature signed
    with LEAD_AGENT_SECRET, then its area (`off` -> 404 module_off). Nginx also refuses /api/v1/integrations/ from
    outside, so the call comes over the private Docker network only. Its own secret: one leaked key opens one feed."""
    area = "lead_agent"
    if area not in AREAS:
        raise ValueError(f"unknown area {area!r}")

    async def checker(request: Request) -> None:
        secret = settings.LEAD_AGENT_SECRET
        if len(secret) < MIN_KEY_LENGTH:
            raise AppError(503, "feed_not_configured", "This feed is not set up on this server.")
        too_big = AppError(413, "too_large", "This request is too big.")
        try:
            if int(request.headers.get("content-length") or 0) > LEAD_AGENT_MAX_BODY:
                raise too_big
        except ValueError:
            raise AppError(400, "bad_request", "Bad Content-Length.") from None
        # Read it ourselves and stop at the cap: this call comes over the private network, not through Nginx's own
        # 1 MB cap, and a body sent in chunks has no Content-Length to check first. (The route takes no body
        # parameter, so FastAPI never reads it in full before this check.)
        chunks, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > LEAD_AGENT_MAX_BODY:
                raise too_big
            chunks.append(chunk)
        body = b"".join(chunks)
        request._body = body  # Starlette's own cache: the route reads it again with request.body()
        try:
            ts = int(request.headers.get("x-lead-agent-timestamp", ""))
        except ValueError:
            ts = 0
        given = request.headers.get("x-lead-agent-signature", "")
        expected = lead_agent_signature(secret, ts, request.method, request.url.path, body)
        if not ts or not given or not hmac.compare_digest(given.encode(), expected.encode()):
            log.warning("service_key.refused", extra={"area": area})
            raise AppError(401, "bad_signature", "Missing or wrong signature.")
        if abs(time.time() - ts) > LEAD_AGENT_WINDOW_SECONDS:
            log.warning("service_key.expired", extra={"area": area})
            raise AppError(
                401, "signature_expired", "This call is too old (or the clocks differ). Send it again."
            )
        if not running(area):
            raise AppError(
                404, "module_off", "This part of the portal isn't available yet.", {"module": area}
            )

    checker.module = area  # read by the route map test (tests/test_modules.py)
    return checker
